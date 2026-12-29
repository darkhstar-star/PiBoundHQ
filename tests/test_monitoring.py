import json
from pathlib import Path
import tempfile
import struct
import unittest
from unittest.mock import patch
from monitoring import Archive, endpoint, configured_upstreams, resolver_rows, read_health, probe, check_response, QUESTION, compare_resource
from test_offline import OfflineTests

class MonitoringTests(unittest.TestCase):
    def test_upstream_config_includes_unused(self):
        configured=configured_upstreams({'config':{'dns':{'upstreams':['192.168.1.1','192.168.1.2#5335']}}})
        rows=resolver_rows(configured,[{'ip':'cache','count':3,'port':-1},{'ip':'192.168.1.1','port':53,'count':4}])
        self.assertEqual(len(rows),2)
        self.assertEqual(rows[1]['port'],5335)
        self.assertTrue(rows[1]['configured'])
        self.assertIsNone(rows[1]['queries'])
        self.assertEqual(endpoint('2001:db8::1#5335'),('2001:db8::1',5335))
    def test_observed_only_does_not_claim_configured(self):
        rows=resolver_rows(None,[{'ip':'192.168.1.1','port':53,'count':4}])
        self.assertIsNone(rows[0]['configured'])
    def test_malformed_config_is_not_empty_verified(self):
        for config in ({},{'config':{'dns':{'upstreams':None}}}):
            with self.assertRaises(ValueError):configured_upstreams(config)
    def test_offline_retains_last_verified_configuration(self):
        class Client:
            config={'name':'Main','url':'http://main'}
        previous={'config_status':'verified','rows':[{'host':'192.168.1.1','port':53,'configured':True}]}
        result=read_health(Client(),{'online':False},previous)
        self.assertEqual(result['config_status'],'last verified')
        self.assertTrue(result['rows'][0]['last_configured'])
        self.assertIsNone(result['rows'][0]['configured'])
    def test_fallback_expected_addresses_not_claimed_configured(self):
        class Client:
            config={'name':'Main','url':'http://main','expected_upstreams':['192.168.1.2#53']}
        result=read_health(Client(),{'online':False})
        self.assertEqual(result['config_status'],'manual expectation')
        self.assertTrue(result['rows'][0]['expected'])
        self.assertIsNone(result['rows'][0]['configured'])
    def test_probe_skips_public_loopback_and_hostname(self):
        with patch('monitoring.socket.socket') as sk:
            for host in ('127.0.0.1','8.8.8.8','localhost','::1','169.254.1.1'):
                self.assertEqual(probe(host,53)['status'],'not tested')
            sk.assert_not_called()
    def test_dns_reply_validation(self):
        ident=321
        packet=struct.pack('!6H',ident,0x8180,1,1,0,0)+QUESTION+b'\xc0\x0c'+struct.pack('!HHIH',2,1,30,3)+b'\x01a\x00'
        self.assertEqual(check_response(packet,ident),'healthy')
        with self.assertRaises(ValueError):check_response(packet,ident+1)
        with self.assertRaises(ValueError):check_response(packet[:-6],ident)
        self.assertEqual(check_response(struct.pack('!6H',ident,0x8182,1,0,0,0)+QUESTION,ident),'rcode 2')
    def test_comparison_recognizes_only_left_and_enabled_change(self):
        a={'lists':[{'address':'https://example.test/a','type':0,'enabled':True},{'address':'https://example.test/b','type':0,'enabled':False}]}
        b={'lists':[{'address':'https://example.test/b','type':0,'enabled':True},{'address':'https://example.test/c','type':0,'enabled':True}]}
        r=compare_resource(a,b,'lists')
        self.assertEqual((r['only_main_count'],r['only_secondary_count'],r['different_count']),(1,1,1))
        with self.assertRaises(ValueError):compare_resource({},b,'lists')
    def test_archive_retention_gaps_and_rolling_values(self):
        with tempfile.TemporaryDirectory() as tmp:
            archive=Archive(Path(tmp)/'monitor.sqlite3')
            now=1800000000
            s={'url':'http://a','online':True,'summary':{'queries':{'total':100,'blocked':25,'cached':10}},'latency_ms':8}
            archive.record([s],now-91*86400)
            archive.record([s],now-120,probes={('192.168.1.1',53):{'status':'healthy','latency_ms':12}})
            archive.record([s|{'online':False}],now-60,probes={('192.168.1.1',53):{'status':'failed','latency_ms':None}})
            out=archive.history(['http://a'],now-92*86400,now,60)[0]['samples']
            self.assertEqual(len(out),2)
            self.assertEqual(out[0]['total'],100)
            self.assertIsNone(out[1]['total'])
            self.assertEqual(out[1]['availability'],0)
            dns=archive.resolver_history(['192.168.1.1#53'],now-180,now,60)[0]['samples']
            self.assertEqual(len(dns),2)
            self.assertEqual(dns[0]['latency'],12)
            self.assertIsNone(dns[1]['latency'])
            archive.transitions([('a','healthy','A')],now)
            archive.transitions([('a','healthy','A')],now+1)
            archive.transitions([('a','offline','A')],now+2)
            self.assertEqual([x['status'] for x in archive.recent({'a'})],['offline','healthy'])

class MonitorEndpointTests(unittest.TestCase):
    setUp=OfflineTests.setUp
    tearDown=OfflineTests.tearDown
    handler=OfflineTests.handler
    def test_monitor_endpoints_authenticated(self):
        for path in ['/api/monitor','/api/monitor/history','/api/monitor/compare']:
            h=self.handler(path,auth=False);h.do_GET();self.assertEqual(h.status,401)
    def test_archive_query_validated(self):
        h=self.handler('/api/monitor/history?days=999');h.do_GET();self.assertEqual(h.status,400)
        h=self.handler('/api/monitor/history?days=1');h.do_GET();self.assertEqual(h.status,200)
        self.assertIn('resolver_series',json.loads(h.wfile.getvalue()))

del OfflineTests
