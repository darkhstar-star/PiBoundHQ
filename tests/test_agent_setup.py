import base64, io, json, unittest, zipfile
from agent_setup import validate_bundle, bundle
from synchronization import fetch, plan

class AgentSetupTests(unittest.TestCase):
    def test_bundle_contains_private_config_and_installer(self):
        c=validate_bundle({'source':0,'dashboard_url':'https://example.test','targets':['10.77.42.3#5335'],'native_stats':True},[])
        with zipfile.ZipFile(io.BytesIO(base64.b64decode(bundle(c,'pi','test-token')))) as z:
            self.assertEqual(set(z.namelist()),{'agent.py','dnschecks.py','install-agent.sh','AGENT-START.txt','Dockerfile.agent','agent.json','unbound-client.conf','.dockerignore','LICENSE'})
            self.assertIn(b'LicenseRef-MITNC-1.1',z.read('LICENSE'))
            self.assertIn(b'agent.json',z.read('.dockerignore'))
            self.assertIn(b'COPY --chmod=0644',z.read('Dockerfile.agent'))
            self.assertIn(b'/control/unbound.ctl',z.read('unbound-client.conf'))
            cfg=json.loads(z.read('agent.json'))
            self.assertEqual(cfg['id'],'pi')
            self.assertEqual(cfg['token'],'test-token')
            self.assertEqual(cfg['unbound_control'],['unbound-control'])
            self.assertEqual(cfg['targets'],['10.77.42.3#5335'])
            self.assertEqual(z.getinfo('agent.json').external_attr>>16,0o600)
    def test_requires_explicit_http_approval(self):
        p={'source':0,'dashboard_url':'http://10.77.42.2:8088','targets':['10.77.42.3#53']}
        with self.assertRaises(ValueError):validate_bundle(p,[])
        self.assertTrue(validate_bundle(dict(p,allow_private_http=True),[])['allow_private_http'])
    def test_does_not_allow_public_resolver_targets(self):
        with self.assertRaises(ValueError):validate_bundle({'source':0,'dashboard_url':'https://example.test','targets':['8.8.8.8#53']},[])
    def test_sync_ignores_response_metadata(self):
        class Fake:
            def __init__(self,t):self.t=t;self.config={'url':'https://example.test/'+str(t)}
            def resource(self,name,_):
                if name in ('groups','lists','domains','clients'):return {'data':{name:[]}}
                return {'data':{'took':self.t,'config':{'dns':{'hosts':['10.77.42.1 home'],'cnameRecords':[]}}}}
        self.assertEqual(plan(Fake(1),Fake(2))['manual_review'],[])
