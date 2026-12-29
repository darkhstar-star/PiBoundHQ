"""Transport-mocked checks that can also run without socket permissions."""
import io
import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
from urllib.error import HTTPError
from test_dashboard import d

class Transport:
    def __init__(self):
        self.calls=[]
        self.expired=False
        self.offline=False
        self.partial=False
    def open(self, request, timeout):
        self.calls.append(request)
        path=request.full_url.split('/api/')[1]
        if path=='auth':
            assert json.loads(request.data)['password']=='app-secret'
            return io.BytesIO(json.dumps({'session':{'valid':True,'sid':'private-session'}}).encode())
        assert request.get_header('X-ftl-sid')=='private-session'
        if self.offline:
            raise HTTPError(request.full_url,503,'Unavailable',{},None)
        if self.expired:
            self.expired=False
            raise HTTPError(request.full_url,401,'Unauthorized',{},None)
        if path=='history' and self.partial:
            raise HTTPError(request.full_url,404,'Not found',{},None)
        payload={'stats/summary':{'queries':{'total':100,'blocked':25}},'history':{'history':[{'timestamp':1,'total':100,'blocked':25}]},'dns/blocking':{'blocking':'enabled'}}.get(path,{'domains':[{'domain':'example.com','count':9}]})
        return io.BytesIO(json.dumps(payload).encode())

class OfflineTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        d.DATA=Path(self.tmp.name)
        d.CLIENTS=[]
        d.STATE.update(servers=[],updated=None)
        self.client=d.Pihole({'name':'Raspberry Pi','url':'http://pi.home','password':'app-secret'})
        self.transport=Transport()
        self.client.opener=self.transport
    def tearDown(self): self.tmp.cleanup()
    def test_session_reuse_and_renewal(self):
        self.assertTrue(self.client.snapshot()['online'])
        self.assertEqual(sum(r.data is not None for r in self.transport.calls),1)
        self.transport.expired=True
        result=self.client.snapshot()
        self.assertTrue(result['online'])
        self.assertEqual(sum(r.data is not None for r in self.transport.calls),2)
        self.assertEqual(result['summary']['queries']['blocked'],25)
        self.assertEqual(result['top_blocked']['domains'][0]['domain'],'example.com')
    def test_fast_snapshot_refreshes_summary_without_heavy_endpoints(self):
        first=self.client.snapshot()
        self.transport.calls.clear()
        second=self.client.snapshot()
        self.assertEqual([r.full_url.split('/api/')[1] for r in self.transport.calls], ['stats/summary','dns/blocking'])
        self.assertEqual(first['details_at'],second['details_at'])
        self.assertEqual(first['history'],second['history'])
        self.client.details_at-=d.DETAIL_SECONDS+1
        self.transport.calls.clear()
        self.client.snapshot()
        self.assertIn('history',[r.full_url.split('/api/')[1] for r in self.transport.calls])
    def test_optional_failure(self):
        self.transport.partial=True
        result=self.client.snapshot()
        self.assertTrue(result['online'])
        self.assertNotIn('history',result)
        self.assertTrue(result['warnings'])
    def test_offline_retains_original_timestamp(self):
        d.CLIENTS=[self.client]
        d.poll_once()
        stamp=d.STATE['servers'][0]['data_at']
        self.transport.offline=True
        d.poll_once()
        result=d.STATE['servers'][0]
        self.assertFalse(result['online'])
        self.assertTrue(result['stale'])
        self.assertEqual(result['data_at'],stamp)
        self.assertEqual(result['summary']['queries']['total'],100)
    def test_config_private_atomic_and_password_preservation(self):
        items=[{'url':'http://one/admin/','password':'app-secret'},{'url':'https://two/api','password':'second'}]
        d.configure(items)
        self.assertEqual(d.CLIENTS[0].config['url'],'http://one')
        self.assertEqual(os.stat(d.DATA/'config.json').st_mode&0o777,0o600)
        for item in items: item['password']=None
        d.configure(items)
        self.assertEqual(d.CLIENTS[0].config['password'],'app-secret')
        self.assertEqual(d.load_config()[1]['password'],'second')
    def test_config_rejects_duplicates_and_bad_urls(self):
        for bad in ('file:///etc/passwd','http://user:pass@host','http://host?query=1','http://host:abc'):
            with self.assertRaises(ValueError): d.validate_config([{'url':bad},{'url':'http://other'}],[])
        with self.assertRaises(ValueError): d.validate_config([{'url':'http://same'},{'url':'http://same/admin'}],[])
    def handler(self,path='/api/config',auth=True):
        handler=d.Handler.__new__(d.Handler)
        handler.path=path
        handler.headers={}
        if auth:
            import base64
            handler.headers['Authorization']='Basic '+base64.b64encode(b'admin:dashboard-test-password').decode()
        handler.wfile=io.BytesIO()
        handler.send_response=lambda code:setattr(handler,'status',code)
        handler.send_header=lambda *args:None
        handler.end_headers=lambda:None
        d.PASSWORD='dashboard-test-password'
        return handler
    def test_config_response_redacts_credentials(self):
        d.CLIENTS=[self.client]
        handler=self.handler()
        handler.do_GET()
        body=handler.wfile.getvalue()
        self.assertNotIn(b'app-secret',body)
        self.assertNotIn(b'private-session',body)
        self.assertTrue(json.loads(body)['servers'][0]['has_password'])
    def test_auth_protection(self):
        handler=self.handler(auth=False)
        handler.do_GET()
        self.assertEqual(handler.status,401)
        self.assertEqual(handler.wfile.getvalue(),b'')
    def test_cross_origin_protection(self):
        handler=self.handler()
        handler.headers.update({'Origin':'http://foreign.example','Host':'local.home:8088','Content-Type':'application/json'})
        handler.do_POST()
        self.assertEqual(handler.status,403)
    def test_no_pihole_mutation_endpoint(self):
        handler=self.handler('/api/disable')
        handler.do_POST()
        self.assertEqual(handler.status,404)
