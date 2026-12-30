import base64
import importlib.util
import json
import os
from pathlib import Path
import tempfile
import sys
sys.path.insert(0, str(Path(__file__).parents[1]))
import threading
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.request import Request, urlopen
from urllib.error import HTTPError

spec = importlib.util.spec_from_file_location('dashboard', Path(__file__).parents[1] / 'server.py')
d = importlib.util.module_from_spec(spec)
spec.loader.exec_module(d)

class MockPihole(BaseHTTPRequestHandler):
    auth_calls = 0
    expire_once = False
    offline = False
    partial = False
    def log_message(self, *_): pass
    def send_json(self, payload, code=200):
        raw = json.dumps(payload).encode()
        self.send_response(code)
        self.send_header('Content-Length', str(len(raw)))
        self.end_headers()
        self.wfile.write(raw)
    def do_POST(self):
        payload = json.loads(self.rfile.read(int(self.headers['Content-Length'])))
        if self.path != '/api/auth' or payload.get('password') != 'pihole-app-secret':
            return self.send_json({}, 401)
        type(self).auth_calls += 1
        self.send_json({'session': {'valid': True, 'sid': 'test-session'}})
    def do_GET(self):
        if type(self).offline:
            return self.send_json({}, 503)
        if self.headers.get('X-FTL-SID') != 'test-session':
            return self.send_json({}, 401)
        if type(self).expire_once:
            type(self).expire_once = False
            return self.send_json({}, 401)
        if self.path == '/api/stats/summary':
            return self.send_json({'queries': {'total': 100, 'blocked': 25, 'cached': 30}, 'clients': {'active': 3}, 'gravity': {'domains_being_blocked': 500}})
        if type(self).partial and self.path == '/api/history':
            return self.send_json({}, 404)
        if self.path == '/api/history':
            return self.send_json({'history': [{'timestamp': 1700000000, 'total': 100, 'blocked': 25}]})
        if self.path.startswith('/api/stats/top_domains'):
            return self.send_json({'domains': [{'domain': 'example.com', 'count': 25}]})
        if self.path == '/api/dns/blocking':
            return self.send_json({'blocking': 'enabled'})
        self.send_json({}, 404)

class DashboardTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        d.DATA = Path(cls.tmp.name)
        d.PASSWORD = 'dashboard-test-password'
        try:
            cls.mock = ThreadingHTTPServer(('127.0.0.1', 0), MockPihole)
        except PermissionError:
            cls.tmp.cleanup()
            raise unittest.SkipTest('This environment does not permit network listeners.')
        cls.web = ThreadingHTTPServer(('127.0.0.1', 0), d.Handler)
        for server in (cls.mock, cls.web):
            threading.Thread(target=server.serve_forever, daemon=True).start()
        cls.mock_url = 'http://127.0.0.1:' + str(cls.mock.server_port)
        cls.web_url = 'http://127.0.0.1:' + str(cls.web.server_port)
    @classmethod
    def tearDownClass(cls):
        for server in (cls.mock, cls.web): server.shutdown(); server.server_close()
        cls.tmp.cleanup()
    def setUp(self):
        MockPihole.offline = MockPihole.expire_once = MockPihole.partial = False
        MockPihole.auth_calls = 0
        d.CLIENTS = []
        d.STATE.update(servers=[], updated=None)
    def client(self):
        return d.Pihole({'name': 'Mock', 'url': self.mock_url, 'password': 'pihole-app-secret'})
    def web_request(self, path, payload=None, auth=True, origin=None):
        headers = {}
        if auth: headers['Authorization'] = 'Basic ' + base64.b64encode(b'admin:dashboard-test-password').decode()
        if payload is not None: headers['Content-Type'] = 'application/json'
        if origin: headers['Origin'] = origin
        request = Request(self.web_url + path, data=json.dumps(payload).encode() if payload is not None else None, headers=headers)
        with urlopen(request) as response: return response.read()
    def test_real_http_authentication_and_session_renewal(self):
        c = self.client()
        self.assertTrue(c.snapshot()['online'])
        self.assertEqual(MockPihole.auth_calls, 1)
        MockPihole.expire_once = True
        result = c.snapshot()
        self.assertTrue(result['online'])
        self.assertEqual(MockPihole.auth_calls, 2)
        self.assertEqual(result['summary']['queries']['total'], 100)
        self.assertEqual(result['history']['history'][0]['blocked'], 25)
    def test_partial_endpoint_failure_keeps_server_online(self):
        MockPihole.partial = True
        result = self.client().snapshot()
        self.assertTrue(result['online'])
        self.assertIn('history:', result['warnings'][0])
    def test_offline_retains_marked_snapshot(self):
        d.CLIENTS = [self.client()]
        d.poll_once()
        timestamp = d.STATE['servers'][0]['data_at']
        MockPihole.offline = True
        d.poll_once()
        result = d.STATE['servers'][0]
        self.assertFalse(result['online'])
        self.assertTrue(result['stale'])
        self.assertEqual(result['data_at'], timestamp)
        self.assertEqual(result['summary']['queries']['total'], 100)
    def test_password_never_returned_and_file_is_private(self):
        config = [{'name': 'A', 'url': self.mock_url, 'password': 'pihole-app-secret'}, {'name': 'B', 'url': 'http://127.0.0.1:9', 'password': 'second-secret'}]
        self.web_request('/api/config', {'servers': config})
        body = self.web_request('/api/config')
        self.assertNotIn(b'pihole-app-secret', body)
        self.assertNotIn(b'second-secret', body)
        self.assertTrue(json.loads(body)['servers'][0]['has_password'])
        self.assertEqual(os.stat(d.DATA / 'config.json').st_mode & 0o777, 0o600)
        config[0]['password'] = None
        config[1]['password'] = None
        self.web_request('/api/config', {'servers': config})
        self.assertEqual(d.CLIENTS[0].config['password'], 'pihole-app-secret')
    def test_auth_and_cross_origin_write_protection(self):
        for path in ('/', '/api/stats', '/api/config', '/app.js'):
            with self.assertRaises(HTTPError) as error: self.web_request(path, auth=False)
            self.assertEqual(error.exception.code, 401)
        with self.assertRaises(HTTPError) as error:
            self.web_request('/api/config', {'servers': []}, origin='http://other.example')
        self.assertEqual(error.exception.code, 403)
        self.assertEqual(json.loads(self.web_request('/healthz', auth=False)), {'ok': True})
    def test_config_validation_and_admin_normalization(self):
        config = [{'url': 'http://pihole.home:8080/admin/'}, {'url': 'https://other.home/proxy/api'}]
        result = d.validate_config(config, [])
        self.assertEqual(result[0]['url'], 'http://pihole.home:8080')
        self.assertEqual(result[1]['url'], 'https://other.home/proxy')
        for url in ('file:///etc/passwd', 'http://user:pass@host', 'http://host?x=1', 'http://host:bad'):
            with self.assertRaises(ValueError): d.validate_config([{'url': url}, {'url': 'http://other'}], [])
        with self.assertRaises(ValueError): d.validate_config([{'url': 'http://same'}, {'url': 'http://same/admin'}], [])
    def test_readonly_and_escaping_headers(self):
        body = self.web_request('/')
        self.assertIn(b'PiBoundHQ', body)
        with self.assertRaises(HTTPError) as error:
            self.web_request('/api/disable', {})
        self.assertEqual(error.exception.code, 404)

if __name__ == '__main__': unittest.main()
