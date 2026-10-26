"""Explicit disposable browser fixture; never starts against a user's database."""
from pathlib import Path
import os, sys, tempfile, threading
ROOT=Path(__file__).resolve().parents[3]
sys.path.insert(0,str(ROOT))
from alembic import command
from alembic.config import Config
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from fastapi.testclient import TestClient
from services.studio_api.models import RoleAssignment
from services.studio_api.main import create_app
from services.studio_api.evaluation_worker import EvaluationWorker
from services.super_agent.orchestrator import RuntimeService
from services.studio_api.tests.test_manifest_registry import create_manifest_version, promote
from services.studio_api.seed_release_helpers import activate

def main():
    with tempfile.TemporaryDirectory(prefix="studio-browser-") as directory:
        os.environ["DATABASE_URL"]="sqlite:///"+str(Path(directory)/"browser.db")
        os.environ["STUDIO_ARTIFACT_DIR"]=str(Path(directory)/"artifacts")
        engine=create_engine(os.environ["DATABASE_URL"])
        config=Config(str(ROOT/"alembic.ini"))
        with engine.begin() as connection:
            config.attributes["connection"]=connection
            command.upgrade(config,"head")
        factory=sessionmaker(engine,expire_on_commit=False)
        with factory.begin() as db:
            for subject,role in [("reviewer","SUPER_ADMIN"),("consumer","AUTHENTICATED_USER"),("builder","AGENT_OWNER"),("fresh","AGENT_OWNER")]:
                db.add(RoleAssignment(subject=subject,role=role,scope_type="platform",scope_id="*"))
        # Bounded reflection is exercised with recorded repeated nodes, using real runtime.
        class Checker:
            def evaluate(self,context):return context.replans>0
        service=RuntimeService(factory,evaluator=Checker())
        app=create_app(factory,{"admin":{"name":"reviewer"},"user":{"name":"consumer"},"owner":{"name":"builder"},"fresh":{"name":"fresh"}},
            cors_origins=["http://127.0.0.1:5178"],runtime_service=service)
        with TestClient(app) as client:
            client.headers["Authorization"]="Bearer owner"
            agent=client.post("/agents",json={"name":"Browser runtime fixture"}).json()
            version=create_manifest_version(client,agent["id"]).json()
            promote(client,version,["DEV_READY"])
            activate(factory,version["id"],"DEV")
        stop=threading.Event()
        worker=EvaluationWorker(factory)
        def work():
            while not stop.wait(.1):worker.drain("browser-worker")
        thread=threading.Thread(target=work,daemon=True);thread.start()
        try:
            import uvicorn
            uvicorn.run(app,host="127.0.0.1",port=8018,log_level="warning")
        finally:
            stop.set();thread.join(timeout=10);worker.call_pool.shutdown(wait=True);engine.dispose()
if __name__=="__main__":main()
