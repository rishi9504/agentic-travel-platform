import pytest
from sqlalchemy import select
from fastapi.testclient import TestClient
from services.studio_api.main import create_app
from services.studio_api.models import RoleAssignment, EvaluationRun
from services.studio_api.evaluation_worker import EvaluationWorker
from .test_evaluation import assets,freeze,submit_run
from .test_rbac import headers

def test_plugin_metadata_and_malformed_config_rejected_before_publish(client):
    definition=client.post('/evaluators',headers=headers('admin'),json={'name':'validated'}).json()
    metadata=client.get('/evaluator-plugins',headers=headers('admin')).json()
    assert len(metadata)==5 and all(x['configuration_schema']['additionalProperties'] is False for x in metadata)
    base={'metric_key':'quality','family':'DETERMINISTIC','adapter_key':'deterministic.output_schema.v1'}
    for config in [{'required_fields':'bad'},{'import':'os.system'},{'required_fields':[3]}]:
        response=client.post('/evaluators/'+definition['id']+'/versions',headers=headers('admin'),json={**base,'configuration':config})
        assert response.status_code==422
    assert client.get('/evaluator-versions',headers=headers('admin')).json()==[]
    good=client.post('/evaluators/'+definition['id']+'/versions',headers=headers('admin'),json={**base,'configuration':{'required_fields':['answer']}})
    assert good.status_code==201
    assert client.get('/evaluator-versions?evaluator_id='+definition['id'],headers=headers('admin')).json()[0]['id']==good.json()['id']

def test_asset_pages_drafts_and_empty_definition_recovery(client):
    admin=headers('admin')
    for i in range(23):assert client.post('/evaluation-datasets',headers=admin,json={'name':f'page-{i}','purpose':'REGRESSION','visibility':'VISIBLE'}).status_code==201
    first=client.get('/evaluation-datasets?limit=20',headers=admin).json()
    second=client.get('/evaluation-datasets?limit=20&offset=20',headers=admin).json()
    assert len(first)==20 and len(second)==3 and not ({x['id'] for x in first}&{x['id'] for x in second})
    dv=client.post('/evaluation-datasets/'+first[0]['id']+'/versions',headers=admin).json()
    assert client.get('/dataset-versions',headers=admin).json()==[]
    assert client.get('/dataset-versions?status=ALL&dataset_id='+first[0]['id'],headers=admin).json()[0]['id']==dv['id']
    assert client.get('/dataset-versions?status=ALL&dataset_id='+second[0]['id'],headers=admin).json()==[]
    for path in ['/evaluators','/evaluation-suites']:
        obj=client.post(path,headers=admin,json={'name':'recover-empty'}).json()
        assert obj['id'] in {x['id'] for x in client.get(path,headers=admin).json()}
        assert obj['id'] not in {x['id'] for x in client.get(path,headers=headers('viewer')).json()}

def test_workspace_run_scope_hidden_summary_and_current_revocation(client,factory,version):
    _,dv,_,sv=assets(client,hidden=True)
    freeze(client,version)
    run=submit_run(client,version['id'],dv,sv,key='hidden-workspace',token='evaluator').json()
    response=client.get('/evaluation-runs').json()
    assert response[0]['id']==run['id'] and response[0]['certification_summary']=='RESTRICTED'
    for key in ['total_cases','dataset_version_id','snapshot_hash','context_revision_id','quality_observations_published']:
        assert key not in response[0]
    assert client.get('/evaluation-runs/'+run['id']+'/artifacts').status_code==403
    assert client.get('/evaluation-runs',headers=headers('other')).status_code==403
    with factory.begin() as db:
        for row in db.scalars(select(RoleAssignment).where(RoleAssignment.subject=='builder')):db.delete(row)
    assert client.get('/evaluation-runs').status_code==403

def test_real_worker_case_artifact_pages_safe_download_and_exact_retry(client,factory,version,tmp_path,monkeypatch):
    monkeypatch.setenv('STUDIO_ARTIFACT_DIR',str(tmp_path/'evidence'))
    dataset,_,_,sv=assets(client)
    admin=headers('admin')
    dv=client.post('/evaluation-datasets/'+dataset['id']+'/versions',headers=admin).json()
    cases=[{'case_key':f'case-{i}','input':{'fixture_output':i,'artifacts':[{'content':f'evidence-{i}','media_type':'text/plain'}]},'reference':{'expected':i}} for i in range(25)]
    assert client.post('/dataset-versions/'+dv['id']+'/cases',headers=admin,json={'cases':cases}).status_code==201
    dv=client.post('/dataset-versions/'+dv['id']+'/publish',headers=admin).json()
    freeze(client,version)
    response=submit_run(client,version['id'],dv,sv,key='workspace-exact')
    assert response.status_code==202
    id=response.json()['id']
    assert submit_run(client,version['id'],dv,sv,key='workspace-exact').json()['id']==id
    assert submit_run(client,version['id'],dv,sv,key='workspace-exact',baseline='unknown').status_code!=202
    worker=EvaluationWorker(factory)
    try:assert worker.drain('workspace-tests')==25
    finally:worker.call_pool.shutdown(wait=True)
    with TestClient(create_app(factory,{'owner':{'name':'builder'},'other':{'name':'other'}})) as api:
        api.headers['Authorization']='Bearer owner'
        run=api.get('/evaluation-runs/'+id).json()
        assert run['state']=='COMPLETED' and run['total_cases']==25 and run['quality_observations_published'] is True
        assert run['evidence_eligibility']=='POLICY_ASSESSMENT_REQUIRED'
        c1=api.get('/evaluation-runs/'+id+'/cases?limit=20').json();c2=api.get('/evaluation-runs/'+id+'/cases?limit=20&offset=20').json()
        assert len(c1)==20 and len(c2)==5
        a1=api.get('/evaluation-runs/'+id+'/artifacts?limit=20').json();a2=api.get('/evaluation-runs/'+id+'/artifacts?limit=20&offset=20').json()
        assert len(a1)==20 and len(a2)==5 and 'store_key' not in str(a1+a2)
        assert api.get('/evaluation-artifacts/'+a1[0]['id']).text.startswith('evidence-')
        assert api.get('/evaluation-artifacts/'+a1[0]['id'],headers={'Authorization':'Bearer other'}).status_code==403
        assert api.get('/evaluation-runs?limit=101').status_code==422
        # Even an incorrectly visible artifact cannot weaken its hidden run's boundary.
        with factory.begin() as db:db.get(EvaluationRun,id).classification='HIDDEN'
        assert api.get('/evaluation-artifacts/'+a1[0]['id']).status_code==403
