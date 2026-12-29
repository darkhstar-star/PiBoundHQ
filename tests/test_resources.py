import json
import sys
from pathlib import Path
import unittest
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).parents[1]))
from resources import RESOURCES, build_path, redact
from prepare_truenas import deployment
from test_offline import OfflineTests
from test_dashboard import d

class ResourceTests(unittest.TestCase):
    def test_catalog_contains_only_curated_readonly_data(self):
        self.assertGreaterEqual(len(RESOURCES),40)
        for _,path,_,_ in RESOURCES.values():
            self.assertNotIn('auth',path)
            self.assertNotIn('action/',path)
            self.assertNotEqual(path,'config')
        with self.assertRaises(ValueError):build_path('../auth/app',{})
        with self.assertRaises(ValueError):build_path('summary',{'path':'auth/app'})
    def test_query_filters_are_encoded_and_bounded(self):
        path=build_path('queries',{'domain':'*.example.com','client_ip':'192.0.2.1','length':'100','start':'50','disk':'true'})
        self.assertIn('domain=%2A.example.com',path)
        self.assertIn('length=100',path)
        for value in ('0','201','nan','inf','-1'):
            with self.assertRaises(ValueError):build_path('queries',{'length':value})
        with self.assertRaises(ValueError):build_path('queries',{'sid':'oops'})
    def test_database_range_required_and_limited(self):
        with self.assertRaises(ValueError):build_path('db_history',{})
        with self.assertRaises(ValueError):build_path('db_history',{'from':'200','until':'100'})
        with self.assertRaises(ValueError):build_path('db_history',{'from':'100','until':str(100+32*86400)})
        self.assertIn('from=100.0',build_path('db_history',{'from':'100','until':'200'}))
    def test_lookup_cannot_escape_path(self):
        self.assertTrue(build_path('search',{'domain':'example.com'}).startswith('search/example.com?'))
        for name in ('../auth','example.com?sid=x','x#x','x\\x',''):
            with self.assertRaises(ValueError):build_path('search',{'domain':name})
    def test_nested_secrets_redacted_without_losing_metrics(self):
        result=redact({'system':{'password':'x','queries':125,'API_TOKEN':'s'},'sensors':[{'value':43}],'sid':'session'})
        self.assertEqual(result['system']['queries'],125)
        self.assertEqual(result['system']['password'],'[redacted]')
        self.assertNotIn('session',json.dumps(result))
        self.assertEqual(result['sensors'][0]['value'],43)
    def test_migration_reuses_exact_volume_port_and_env(self):
        container={'Config':{'Labels':{'com.docker.compose.project':'twinhole'}},'Mounts':[{'Destination':'/data','Type':'volume','Name':'myproject_twinhole-data'}],'HostConfig':{'PortBindings':{'8080/tcp':[{'HostIp':'192.168.100.2','HostPort':'8088'}]}}}
        result=deployment(container,Path('/mnt/SSD_data/apps/twinhole/.env'))
        service=result['services']['twinhole']
        self.assertEqual(result['volumes']['existing-data'],{'external':True,'name':'myproject_twinhole-data'})
        self.assertEqual(service['ports'],['192.168.100.2:8088:8080'])
        self.assertEqual(service['pull_policy'],'never')
        self.assertNotIn('build',service)
        self.assertEqual(result['x-portals'][0]['port'],8088)
        self.assertEqual(result['x-portals'][0]['name'],'Web UI')
        self.assertNotIn('DASHBOARD_PASSWORD',json.dumps(result))
        container['Config']['Labels']['com.docker.compose.project']='ix-twinhole'
        with self.assertRaises(ValueError):deployment(container,Path('/tmp/.env'))
    def test_migration_refuses_missing_storage(self):
        with self.assertRaises(ValueError):deployment({'Mounts':[]},Path('/tmp/.env'))

class ProxyTests(unittest.TestCase):
    setUp = OfflineTests.setUp
    tearDown = OfflineTests.tearDown
    handler = OfflineTests.handler
    def test_catalog_and_data_handler(self):
        d.CLIENTS=[self.client]
        handler=self.handler('/api/resources')
        handler.do_GET()
        self.assertGreaterEqual(len(json.loads(handler.wfile.getvalue())['resources']),40)
        handler=self.handler('/api/data?server=0&resource=summary')
        handler.do_GET()
        self.assertEqual(handler.status,200)
        result=json.loads(handler.wfile.getvalue())
        self.assertEqual(result['data']['queries']['total'],100)
        self.assertNotIn('app-secret',handler.wfile.getvalue().decode())
    def test_resource_cache_limits_requests(self):
        self.client.resource('summary',{})
        before=len(self.transport.calls)
        self.client.resource('summary',{})
        self.assertEqual(len(self.transport.calls),before)
    def test_no_arbitrary_path_or_server_index(self):
        d.CLIENTS=[self.client]
        for url in ('/api/data?server=-1&resource=summary','/api/data?server=0&resource=auth','/api/data?server=0&server=1&resource=summary','/api/data?server=0&resource=summary&path=auth/app'):
            handler=self.handler(url);handler.do_GET();self.assertEqual(handler.status,400)
    def test_data_endpoint_requires_dashboard_login(self):
        handler=self.handler('/api/data?server=0&resource=summary',auth=False)
        handler.do_GET();self.assertEqual(handler.status,401)

# Avoid collecting the base class as a second imported test suite.
del OfflineTests
