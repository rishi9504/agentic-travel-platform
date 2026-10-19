"""Status-only recovery and bounded retention purge; never replay adapter work."""
import argparse,json
from services.studio_api.database import session_factory
from .orchestrator import RuntimeService

def main():
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('--purge',action='store_true');args=parser.parse_args()
    store=RuntimeService(session_factory()).store
    print(json.dumps({'interrupted':store.recover(),'purged':store.purge() if args.purge else 0}))
if __name__=='__main__':main()
