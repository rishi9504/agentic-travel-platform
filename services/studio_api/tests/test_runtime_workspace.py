from sqlalchemy import select
from services.studio_api.models import RoleAssignment
from services.studio_api.runtime_models import RuntimeTrace,RuntimeControl
from services.super_agent.orchestrator import RuntimeService
from services.studio_api.authorization import Principal

def test_owner_history_detail_pagination_and_current_permissions(client,factory):
    client.headers['Authorization']='Bearer user'
    service=RuntimeService(factory)
    ids=[service.run(Principal('consumer'),{'query':'Hello'},str(i))['id'] for i in range(3)]
    response=client.get('/runtime/requests?limit=2')
    assert response.status_code==200
    page=response.json()
    assert len(page['items'])==2 and page['next_offset']==2
    assert len(client.get('/runtime/requests?limit=2&offset=2').json()['items'])==1
    assert client.get('/runtime/requests?limit=101').status_code==422
    detail=client.get('/runtime/requests/'+ids[0]).json()
    assert detail['environment']=='PROD' and detail['created_at']
    assert all(set(t)=={'id','created_at','node','status','elapsed_ms','code'} for t in detail['trace'])
    assert 'query' not in detail and '_scopes' not in detail
    client.headers['Authorization']='Bearer admin'
    assert client.get('/runtime/requests/'+ids[0]).status_code==404
    assert client.get('/runtime/requests').json()['items']==[]
    with factory.begin() as db:
        for role in db.scalars(select(RoleAssignment).where(RoleAssignment.subject=='consumer')):db.delete(role)
    client.headers['Authorization']='Bearer user'
    assert client.get('/runtime/requests').status_code==403
    assert client.get('/runtime/requests/'+ids[0]).status_code==403

def test_trace_repeat_identity_order_and_safe_parent_links(client,factory):
    service=RuntimeService(factory)
    result=service.run(Principal('consumer'),{'query':'Hello'},'repeats')
    with factory.begin() as db:
        db.add(RuntimeTrace(run_id=result['id'],node='execution',status='SUCCEEDED',elapsed_ms=1))
        db.add(RuntimeTrace(run_id=result['id'],node='execution',status='FAILED',elapsed_ms=2,code='TEST'))
    client.headers['Authorization']='Bearer user'
    first=client.get('/runtime/requests/'+result['id']).json()
    second=client.get('/runtime/requests/'+result['id']).json()
    assert first['trace']==second['trace']
    assert len([t for t in first['trace'] if t['node']=='execution'])==2
    assert first['parent_id'] is None and first['child_ids']==[]
    with factory.begin() as db:db.get(RuntimeControl,result['id']).result['_scopes']=['unavailable-agent']
    assert client.get('/runtime/requests/'+result['id']).status_code==200  # platform consumer has consume globally

def test_runtime_consumer_workspace_permissions_are_not_studio_grants(client):
    client.headers['Authorization']='Bearer user'
    assert client.get('/workspace-permissions/me').json()['permissions']==['runtime.consume']
    assert client.get('/agents').status_code==403
