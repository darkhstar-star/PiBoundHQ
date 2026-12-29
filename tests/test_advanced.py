from contextlib import closing
import os,tempfile,unittest,time,json
from pathlib import Path
from unittest.mock import patch
from advanced import Advanced, classify, normalize_report, safe_endpoint
from dnschecks import dnssec, benchmark
from synchronization import plan,apply

class Client:
    def __init__(self,name,more=False):
        self.config={'name':name,'url':'http://'+name,'expected_upstreams':['192.168.1.3#53']}
        self.created=[]
        self.data={'groups':{'groups':[{'id':0,'name':'Default','enabled':True}]},
                   'lists':{'lists':[{'address':'https://example.test/a','type':'block','groups':[0],'enabled':True,'date_updated':time.time(),'number':100,'status':1}] if more else []},
                   'domains':{'domains':[]},'clients':{'clients':[]},'local_dns':{'config':{'dns':{'hosts':[]}}},'local_cname':{'config':{'dns':{'cnameRecords':[]}}},'configured_upstreams':{'config':{'dns':{'upstreams':[]}}},'version':{'version':{}}}
    def resource(self,key,p):return {'data':self.data[key]}
    def get(self,key):return self.data[key]
    def create_record(self,path,payload):self.created.append((path,payload))

class InfraTests(unittest.TestCase):
    def setUp(self):
        self.d=tempfile.TemporaryDirectory();self.a=Advanced(Path(self.d.name))
    def tearDown(self):self.d.cleanup()
    def test_agent_token_hashed_and_revoked(self):
        a=self.a.agent_action({'id':'pi1','source':0});token=a['token']
        self.assertNotIn(token,(Path(self.d.name)/'advanced.json').read_text())
        self.assertNotIn('hash',str(self.a.public()))
        self.assertFalse(self.a.ingest('pi1','wrong',{}))
        self.assertTrue(self.a.ingest('pi1',token,{'stats':{'total.num.queries':5,'secret':4}}))
        self.assertEqual(self.a.reports['pi1']['stats'],{'total.num.queries':5})
        self.a.agent_action({'id':'pi1','source':0})
        self.assertFalse(self.a.ingest('pi1',token,{}))
    def test_agent_duplicate_source_rejected(self):
        self.a.agent_action({'id':'pi1','source':0})
        with self.assertRaises(ValueError):self.a.agent_action({'id':'pi2','source':0})
    def test_public_targets_rejected(self):
        with self.assertRaises(ValueError):safe_endpoint('8.8.8.8#53')
        self.assertEqual(safe_endpoint('127.0.0.1#5335'),('127.0.0.1',5335))
    def test_unknown_not_healthy(self):
        self.assertEqual(classify([],[(0,'r')],['healthy']),'unknown')
        self.assertEqual(classify([{'source':0,'target':'r','status':'healthy'}],[(0,'r')],['healthy']),'healthy')
        self.assertEqual(classify([{'source':0,'target':'r','status':'failed'}],[(0,'r')],['healthy']),'degraded')
        self.assertEqual(classify([],[(0,'r')],['failed','failed']),'critical')
    def test_dnssec_bogus_requires_cd(self):
        with patch('dnschecks.query',side_effect=[{'rcode':0,'ad':True,'answers':1},{'rcode':2},{'rcode':0,'answers':1}]):
            self.assertEqual(dnssec('192.168.1.3',53)['status'],'healthy')
        with patch('dnschecks.query',side_effect=[{'rcode':0,'ad':True,'answers':1},{'rcode':2},None]):
            self.assertEqual(dnssec('192.168.1.3',53)['status'],'unknown')
    def test_benchmarks_ignore_failed_answers(self):
        with patch('dnschecks.query',side_effect=[{'rcode':0,'answers':1,'ms':12},None,{'rcode':0,'answers':1,'ms':17}]):
            self.assertEqual(benchmark('192.168.1.3',53,3),{'samples':2,'attempts':3,'p50':12,'p95':17,'p99':17})
    def test_incident_ack_and_resolution(self):
        with closing(self.a.db()) as c,c:self.a.reconcile(c,[('x','Resolver','failed','critical')],10)
        inc=self.a.incidents()[0];self.a.acknowledge(inc['id'])
        with closing(self.a.db()) as c,c:self.a.reconcile(c,[('x','Resolver','unknown','critical')],20)
        self.assertIsNone(self.a.incidents()[0]['closed'])
        with closing(self.a.db()) as c,c:self.a.reconcile(c,[('x','Resolver','healthy','critical')],30)
        self.assertEqual(self.a.incidents()[0]['closed'],30)
        self.assertEqual(self.a.incidents()[0]['acknowledged'],1)
    def test_webhook_settings_preserve_secret(self):
        self.a.update({'webhook':'https://example.test/token'})
        self.assertTrue(self.a.public()['has_webhook'])
        self.assertNotIn('example.test',str(self.a.public()))
        self.a.update({'webhook':''})
        self.assertTrue(self.a.public()['has_webhook'])
        with self.assertRaises(ValueError):self.a.update({'webhook':'http://example.test'})
    def test_backup_and_worker(self):
        client=Client('pi1',True)
        self.a.update({'enabled':True,'dnssec':False,'benchmark':False,'backup_hours':0})
        self.a.run([client],{'servers':[]},[])
        state=self.a.snapshot()
        self.assertEqual(state['redundancy'],'unknown')
        self.assertEqual(state['lists'][0]['count'],100)
        self.assertTrue(self.a.backup([client])['complete'])
        self.assertEqual(len(self.a.backups()),1)
        self.assertTrue(self.a.history(1))
    def test_preview_no_writes_and_apply_remaps_groups(self):
        left,right=Client('pi1',True),Client('pi2')
        right.data['groups']['groups'][0]['id']=9
        p=plan(left,right)
        self.assertEqual(len(p['additions']),1)
        self.assertEqual(right.created,[])
        result=apply(left,right,p['digest'],lambda:{'complete':True,'filename':'backup.json'})
        self.assertEqual(result['applied'],1)
        self.assertEqual(right.created[0][1]['groups'],[9])
    def test_changed_plan_refuses_write(self):
        left,right=Client('pi1',True),Client('pi2')
        p=plan(left,right);left.data['lists']['lists'][0]['enabled']=False
        with self.assertRaises(ValueError):apply(left,right,p['digest'],lambda:{'complete':True})
        self.assertEqual(right.created,[])
    def test_backup_required(self):
        left,right=Client('pi1',True),Client('pi2')
        p=plan(left,right)
        with self.assertRaises(ValueError):apply(left,right,p['digest'],lambda:{'complete':False})
        self.assertEqual(right.created,[])
