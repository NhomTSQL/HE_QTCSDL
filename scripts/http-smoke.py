"""Owned disposable environment only: production web/BFF, collector, API and DB workflow."""
import os
from pathlib import Path
import sys
from tempfile import TemporaryDirectory

import requests

ROOT = Path(__file__).resolve().parents[1]


def main():
    if os.environ.get('AR_IMMS_VERIFICATION') != '1':
        raise RuntimeError('Run through verify-isolated.py --phase operations, not against a shared database')
    base = os.environ['VERIFY_WEB_URL']
    if not base.startswith('http://127.0.0.1:'):
        raise RuntimeError('Verification target must be loopback')
    password = os.environ['AR_IMMS_DEV_PASSWORD']

    def call(method, path, *, expected=200, token=None, body=None):
        response = requests.request(method, base+path, timeout=15, json=body,
                                    headers={'Authorization':'Bearer '+token} if token else {})
        if response.status_code != expected:
            raise AssertionError(f'{method} {path}: expected {expected}, got {response.status_code}')
        print(f'{method} {path}: {response.status_code}', flush=True)
        return response.json() if response.content and 'application/json' in response.headers.get('content-type','') else response.text

    call('GET', '/')
    assert call('GET','/api/health')['database'] == 'connected'
    call('GET','/api/nodes',expected=401)
    users = {}
    for username in ('admin','operator','technician'):
        users[username] = call('POST','/api/auth/login', body={'username':username, 'password':password})
    admin = users['admin']['access_token']
    operator = users['operator']['access_token']
    technician = users['technician']['access_token']
    assert isinstance(call('GET','/api/nodes',token=technician),list)
    call('GET','/api/audit-logs',token=technician,expected=403)

    # Use the production collector client against Flask over a real TCP connection.
    sys.path.insert(0,str(ROOT/'collector'))
    from agent import Collector
    from metrics import sample_metrics
    with TemporaryDirectory() as temporary:
        collector = Collector(os.environ['BACKEND_URL']+'/telemetry', 'demo-node-key-001',
                              1, 5, str(Path(temporary)/'queue.jsonl'), 100,
                              sync_containers=False, sync_host_specs=False)
        try:
            batch = sample_metrics(1)
            if collector.submit_batch(batch) != len(batch):
                raise AssertionError('Collector did not deliver the sampled batch')
            if not collector.submit({'node_id':1,'metric_type':'cpu_usage_percent','value':99.0,'unit':'%'}):
                raise AssertionError('Collector did not deliver critical CPU sample')
        finally:
            collector.session.close()
    alerts = call('GET','/api/alerts',token=operator)
    assert any(a['node_id']==1 and a['alert_type']=='cpu_usage_percent_OVERLOAD' and a['status'] in ('OPEN','ACKNOWLEDGED') for a in alerts)
    print('Collector -> Flask -> SQL -> alert -> BFF: PASS',flush=True)

    ticket = call('POST','/api/tickets',token=operator,expected=201,
                  body={'node_id':1,'title':'Disposable HTTP verification','priority':'HIGH'})
    path = '/api/tickets/'+str(ticket['id'])
    call('PATCH',path+'/assign',token=operator,
         body={'assigned_to_user_id':users['technician']['user']['id']})
    call('PATCH',path+'/status',token=technician,body={'status':'IN_PROGRESS'})
    call('PATCH',path+'/status',token=technician,body={'status':'CLOSED'},expected=403)
    call('POST',path+'/notes',token=technician,body={'note_text':'Verified cooling in disposable environment.'},expected=201)
    call('POST',path+'/closure-request',token=technician,expected=201,
         body={'summary':'Cooling restored','resolution_details':'Verified airflow and CPU metrics.','maintenance_type':'CORRECTIVE'})
    result = call('POST',path+'/closure-review',token=operator,body={'decision':'APPROVED'})
    assert result['ticket_status']=='CLOSED'
    audit = call('GET','/api/audit-logs',token=admin)
    assert any(str(a.get('target_id'))==str(ticket['id']) for a in audit)
    print('Login -> RBAC -> ticket workflow -> audit through production BFF: PASS',flush=True)


if __name__ == '__main__':
    main()
