import os, tempfile, time, threading, unittest
from unittest.mock import patch
from maintenance import Maintenance,validate
from server import validate_config

class FakePi:
    def __init__(self,n):
        self.config={'url':'http://pi'+str(n),'name':'Pi-hole '+str(n),'dns_target':'192.168.1.'+str(n)+'#53'}
        self.calls=[];self.blocking='enabled';self.timer=None
    def get(self,path):
        return {'queries':{}} if path=='stats/summary' else {'blocking':self.blocking,'timer':self.timer}
    def maintenance_request(self,path,payload):
        self.calls.append((path,payload))
        if path=='dns/blocking':
            self.blocking='enabled' if payload['blocking'] else 'disabled';self.timer=payload.get('timer')

class FlexibleServerTests(unittest.TestCase):
    def test_one_and_four_servers(self):
        for count in (1,2,3,4):
            self.assertEqual(len(validate_config([{'url':f'http://pi{i}'} for i in range(count)],[])),count)
        for count in (0,5):
            with self.assertRaises(ValueError):validate_config([{'url':f'http://pi{i}'} for i in range(count)],[])
    def test_password_retained_by_url_not_position(self):
        old=validate_config([{'url':'http://one','password':'secret-one'},{'url':'http://two','password':'secret-two'}],[])
        out=validate_config([{'url':'http://two','password':None},{'url':'http://new','password':None}],old)
        self.assertEqual([x['password'] for x in out],['secret-two',''])
    def test_agent_sources_follow_url(self):
        from advanced import Advanced
        with tempfile.TemporaryDirectory() as d:
            a=Advanced(d);a.agent_action({'id':'p3','source':2});a.agent_action({'id':'p1','source':0})
            a.remap_sources(['a','b','c'],['c','b'])
            self.assertEqual({x['id']:x['source'] for x in a.public()['agents']},{'p3':0,'p1':None})

class MaintenanceTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.m=Maintenance(self.tmp.name);self.lock=threading.Lock()
        self.env=patch.dict(os.environ,{'TWINHOLE_ENABLE_MAINTENANCE':'1','TWINHOLE_ENABLE_LOG_FLUSH':'0'});self.env.start()
    def tearDown(self):self.env.stop();self.tmp.cleanup()
    def run_job(self,clients,action,targets,**kw):
        payload={'action':action,'targets':targets,'urls':[clients[i].config['url'] for i in targets],'confirm':action.upper()}|kw
        self.m.start(payload,clients,self.lock)
        for _ in range(100):
            s=self.m.snapshot()
            if not s['busy']:return s['jobs'][0]
            time.sleep(.005)
        self.fail('Job did not finish')
    def test_read_only_default(self):
        with patch.dict(os.environ,{'TWINHOLE_ENABLE_MAINTENANCE':'0'}):
            with self.assertRaises(ValueError):self.m.start({},[],self.lock)
    def test_no_arbitrary_actions_or_unbounded_pause(self):
        for action,targets,seconds in [('shell',[0],60),('pause',[0],0),('enable',[0,0],60),('enable',[4],60),('flush_logs',[0],60)]:
            with self.assertRaises(ValueError):validate({'action':action,'targets':targets,'seconds':seconds,'confirm':action.upper()},4)
    def test_single_restart_requires_acknowledgement(self):
        with self.assertRaises(ValueError):validate({'action':'restart','targets':[0],'confirm':'RESTART'},1)
    def test_sequential_stops_when_other_dns_down(self):
        clients=[FakePi(1),FakePi(2)]
        with patch('maintenance.dns_ok',side_effect=lambda c:c is clients[0]):
            job=self.run_job(clients,'restart',[0,1])
        self.assertEqual(job['status'],'stopped');self.assertEqual(clients[0].calls,[]);self.assertEqual(clients[1].calls,[])
    def test_stops_after_first_recovery_fails(self):
        clients=[FakePi(i) for i in range(1,5)]
        with patch('maintenance.dns_ok',return_value=True),patch('maintenance.wait_ready',return_value=False):
            job=self.run_job(clients,'restart',[3,2,1])
        self.assertEqual(job['status'],'stopped');self.assertEqual(clients[3].calls,[('action/restartdns',None)]);self.assertEqual(clients[2].calls,[])
    def test_four_sequential_success(self):
        clients=[FakePi(i) for i in range(1,5)]
        with patch('maintenance.dns_ok',return_value=True),patch('maintenance.wait_ready',return_value=True):
            job=self.run_job(clients,'gravity',[3,0,2,1])
        self.assertEqual(job['status'],'completed');self.assertEqual([s['name'] for s in job['steps'] if s['status']=='completed'],['Pi-hole 4','Pi-hole 1','Pi-hole 3','Pi-hole 2'])
    def test_timed_pause_and_enable(self):
        clients=[FakePi(1)]
        self.assertEqual(self.run_job(clients,'pause',[0],seconds=60)['status'],'completed')
        self.assertEqual(clients[0].calls[-1],('dns/blocking',{'blocking':False,'timer':60}))
        self.assertEqual(self.run_job(clients,'enable',[0])['status'],'completed')
    def test_stale_selection_rejected(self):
        with self.assertRaises(ValueError):self.m.start({'action':'enable','targets':[0],'urls':['http://other'],'confirm':'ENABLE'},[FakePi(1)],self.lock)
    def test_audit_survives_reload(self):
        self.run_job([FakePi(1)],'enable',[0]);self.assertEqual(Maintenance(self.tmp.name).snapshot()['jobs'][0]['status'],'completed')
