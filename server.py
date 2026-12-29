#!/usr/bin/env python3
"""Twinhole: a dependency-free, read-only Pi-hole v6 dashboard."""
import base64
import concurrent.futures
import hmac
import json
import os
from pathlib import Path
import ssl
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.error import HTTPError, URLError
from urllib.parse import urlsplit, parse_qs
from resources import RESOURCES, build_path, redact
from urllib.request import Request, build_opener, HTTPSHandler, ProxyHandler, HTTPRedirectHandler

ROOT = Path(__file__).parent
DATA = Path(os.environ.get('DATA_DIR', ROOT / 'data'))
PASSWORD = os.environ.get('DASHBOARD_PASSWORD', '')
LOCK = threading.RLock()
STATE = {'servers': [], 'updated': None}
CLIENTS = []
POLL_SECONDS = 3
DETAIL_SECONDS = 15

class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None

class Pihole:
    def __init__(self, config):
        self.config = config
        self.sid = None
        self.api_lock = threading.RLock()
        self.cache = {}
        self.snapshot_details = {}
        self.details_at = None
        self.detail_warnings = []
        context = ssl.create_default_context()
        if config.get('insecure_tls'):
            context.check_hostname = False
            context.verify_mode = ssl.CERT_NONE
        self.opener = build_opener(ProxyHandler({}), HTTPSHandler(context=context), NoRedirect())

    def request(self, path, payload=None):
        body = json.dumps(payload).encode() if payload is not None else None
        headers = {'Accept': 'application/json', 'Content-Type': 'application/json'}
        if self.sid:
            headers['X-FTL-SID'] = self.sid
        request = Request(self.config['url'] + '/api/' + path, data=body, headers=headers)
        with self.opener.open(request, timeout=5) as response:
            raw = response.read(8 * 1024 * 1024 + 1)
            if len(raw) > 8 * 1024 * 1024:
                raise ValueError('Response exceeds 8 MiB. Narrow the filters.')
            return json.loads(raw)

    def authenticate(self):
        response = self.request('auth', {'password': self.config.get('password', '')})
        session = response.get('session', {})
        if not session.get('valid'):
            raise ValueError('Authentication failed. Check the Pi-hole app password.')
        self.sid = session.get('sid')

    def get(self, path):
        with self.api_lock:
            return self._get(path)

    def _get(self, path):
        if not self.sid:
            self.authenticate()
        try:
            return self.request(path)
        except HTTPError as error:
            if error.code != 401:
                raise
            error.close()
            self.sid = None
            self.authenticate()
            return self.request(path)

    def resource(self, name, params):
        path = build_path(name, params)
        with self.api_lock:
            cached = self.cache.get(path)
            ttl = 4 if name == 'queries' or name.startswith('log_') else 14
            if cached and time.monotonic() - cached[0] < ttl:
                return cached[1]
            payload = {'resource': name, 'server': self.config['name'], 'fetched_at': time.time(),
                       'data': redact(self._get(path))}
            if len(self.cache) >= 40:
                self.cache.pop(next(iter(self.cache)))
            self.cache[path] = (time.monotonic(), payload)
            return payload

    def snapshot(self):
        result = {'name': self.config['name'], 'url': self.config['url'], 'online': False,
                  'warnings': [], 'checked_at': time.time()}
        try:
            start = time.monotonic()
            result['summary'] = self.get('stats/summary')
            result['latency_ms'] = round((time.monotonic() - start) * 1000)
            result['online'] = True
            result['data_at'] = time.time()
        except Exception as error:
            result['error'] = friendly_error(error)
            self.details_at = None  # Fetch fresh details after reconnection.
            return result
        # Fast summary and blocking checks; heavier endpoints shared by all viewers.
        try:
            result['blocking'] = self.get('dns/blocking')
        except Exception as error:
            result['warnings'].append('blocking: ' + friendly_error(error))
        if self.details_at is None or time.monotonic() - self.details_at >= DETAIL_SECONDS:
            details, warnings = {}, []
            for key, path in [('history', 'history'), ('top_allowed', 'stats/top_domains?count=10&blocked=false'),
                              ('top_blocked', 'stats/top_domains?count=10&blocked=true'),
                              ('top_clients', 'stats/top_clients?count=20'),
                              ('query_types', 'stats/query_types'), ('upstreams', 'stats/upstreams')]:
                try:
                    details[key] = self.get(path)
                except Exception as error:
                    warnings.append(key + ': ' + friendly_error(error))
            self.snapshot_details, self.detail_warnings = details, warnings
            self.details_at = time.monotonic()
            self.details_fetched_at = time.time()
        result.update(self.snapshot_details)
        result['details_at'] = self.details_fetched_at
        result['warnings'].extend(self.detail_warnings)
        return result

def friendly_error(error):
    if isinstance(error, HTTPError):
        error.close()
        return {401: 'Pi-hole rejected the app password.', 403: 'Pi-hole denied API access.',
                404: 'API endpoint not found. Check the URL and Pi-hole v6.'}.get(error.code, 'Pi-hole HTTP error ' + str(error.code))
    if isinstance(error, (TimeoutError, URLError, OSError)):
        return 'Connection failed. Check the address, port, firewall, and TLS certificate.'
    return 'Unexpected Pi-hole response. Check v6 compatibility and app password.'

def validate_config(items, previous):
    if not isinstance(items, list) or len(items) != 2:
        raise ValueError('Configure exactly two Pi-holes.')
    result = []
    for i, item in enumerate(items):
        if not isinstance(item, dict):
            raise ValueError('Invalid server settings.')
        raw = str(item.get('url', '')).strip().rstrip('/')
        parsed = urlsplit(raw)
        if parsed.scheme not in ('http', 'https') or not parsed.hostname or parsed.username or parsed.password or parsed.query or parsed.fragment:
            raise ValueError('Use an HTTP or HTTPS Pi-hole URL without credentials or query parameters.')
        # Accept the normal URL, /admin, or /api, including reverse proxy prefixes.
        if raw.endswith('/admin'):
            raw = raw[:-6]
        if raw.endswith('/api'):
            raw = raw[:-4]
        _ = parsed.port  # Validate port syntax.
        name = str(item.get('name', '')).strip()[:60] or ('Pi-hole ' + str(i + 1))
        password = item.get('password')
        if password is None:
            password = previous[i].get('password', '') if i < len(previous) else ''
        if not isinstance(password, str) or len(password) > 1024:
            raise ValueError('Invalid app password.')
        result.append({'name': name, 'url': raw, 'password': password, 'insecure_tls': item.get('insecure_tls') is True})
    if result[0]['url'] == result[1]['url']:
        raise ValueError('The two Pi-hole URLs must be different.')
    return result

def load_config():
    path = DATA / 'config.json'
    if not path.exists():
        return []
    return validate_config(json.loads(path.read_text()), [])

def configure(items):
    global CLIENTS
    with LOCK:
        previous = [client.config for client in CLIENTS]
        config = validate_config(items, previous)
        DATA.mkdir(parents=True, exist_ok=True)
        temporary = DATA / 'config.tmp'
        descriptor = os.open(temporary, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
        with os.fdopen(descriptor, 'w') as output:
            json.dump(config, output)
        temporary.replace(DATA / 'config.json')
        CLIENTS = [Pihole(item) for item in config]
        STATE.update(servers=[], updated=None)
    WAKE.set()

WAKE = threading.Event()

def poll_once():
    with LOCK:
        clients = CLIENTS[:]
    if not clients:
        return
    with concurrent.futures.ThreadPoolExecutor(max_workers=2) as pool:
        snapshots = list(pool.map(lambda c: c.snapshot(), clients))
    with LOCK:
        if clients == CLIENTS:
            old = {s['url']: s for s in STATE['servers']}
            for s in snapshots:
                if not s['online'] and s['url'] in old and old[s['url']].get('summary'):
                    prior = old[s['url']]
                    for key in ('summary', 'history', 'top_allowed', 'top_blocked', 'blocking', 'data_at', 'latency_ms'):
                        if key in prior:
                            s[key] = prior[key]
                    s['stale'] = True
            STATE.update(servers=snapshots, updated=time.time())

def poll_loop():
    while True:
        WAKE.clear()
        poll_once()
        WAKE.wait(POLL_SECONDS)

class Handler(BaseHTTPRequestHandler):
    def log_message(self, *_):
        pass

    def authorized(self):
        try:
            scheme, encoded = self.headers.get('Authorization', '').split(' ', 1)
            user, password = base64.b64decode(encoded, validate=True).decode().split(':', 1)
            if scheme.lower() == 'basic' and user == 'admin' and hmac.compare_digest(password.encode(), PASSWORD.encode()):
                return True
        except (ValueError, UnicodeError):
            pass
        self.send_response(401)
        self.send_header('WWW-Authenticate', 'Basic realm="Twinhole", charset="UTF-8"')
        self.send_header('Cache-Control', 'no-store')
        self.end_headers()
        return False

    def reply(self, payload, status=200, content_type='application/json'):
        body = json.dumps(payload).encode() if content_type == 'application/json' else payload
        self.send_response(status)
        self.send_header('Content-Type', content_type)
        self.send_header('Content-Length', str(len(body)))
        self.send_header('Cache-Control', 'no-store')
        self.send_header('X-Content-Type-Options', 'nosniff')
        self.send_header('X-Frame-Options', 'DENY')
        self.send_header('Content-Security-Policy', "default-src 'self'; script-src 'self'; style-src 'self'; img-src 'self' data:; connect-src 'self'; frame-ancestors 'none'; base-uri 'none'; form-action 'self'")
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        path = urlsplit(self.path).path
        if path == '/healthz':
            return self.reply({'ok': True})
        if not self.authorized():
            return
        if path == '/api/resources':
            return self.reply({'resources': [{'id': key, 'title': value[0], 'rows_key': value[2], 'group': value[3]} for key, value in RESOURCES.items()], 'version': '2.1'})
        if path == '/api/data':
            try:
                query = parse_qs(urlsplit(self.path).query, keep_blank_values=True)
                if any(len(v) != 1 for v in query.values()):
                    raise ValueError('Duplicate filter.')
                params = {k: v[0] for k,v in query.items()}
                index = int(params.get('server', '-1'))
                resource = params.get('resource', '')
                build_path(resource, params)
                with LOCK:
                    if index < 0 or index >= len(CLIENTS):
                        raise ValueError('Select a configured server.')
                    client = CLIENTS[index]
                return self.reply(client.resource(resource, params))
            except (ValueError, TypeError) as error:
                return self.reply({'error': str(error)}, 400)
            except Exception as error:
                return self.reply({'error': friendly_error(error), 'unavailable': True}, 502)
        if path == '/api/config':
            with LOCK:
                safe = [{k: v for k, v in c.config.items() if k != 'password'} | {'has_password': bool(c.config.get('password'))} for c in CLIENTS]
            return self.reply({'servers': safe})
        if path == '/api/stats':
            with LOCK:
                state = json.loads(json.dumps(STATE))
                state['configured'] = len(CLIENTS) == 2
            return self.reply(redact(state))
        files = {'/': ('index.html', 'text/html; charset=utf-8'), '/health.js': ('health.js', 'text/javascript; charset=utf-8'), '/explorer.js': ('explorer.js', 'text/javascript; charset=utf-8'), '/app.js': ('app.js', 'text/javascript; charset=utf-8'), '/style.css': ('style.css', 'text/css; charset=utf-8')}
        if path in files:
            name, mime = files[path]
            return self.reply((ROOT / 'static' / name).read_bytes(), content_type=mime)
        self.reply({'error': 'Not found'}, 404)

    def do_POST(self):
        if not self.authorized():
            return
        if self.path != '/api/config':
            return self.reply({'error': 'Not found'}, 404)
        # Browser cross-origin form submissions cannot pass this check.
        if self.headers.get('Content-Type', '').split(';')[0] != 'application/json':
            return self.reply({'error': 'JSON required'}, 415)
        origin = self.headers.get('Origin')
        if origin and urlsplit(origin).netloc != self.headers.get('Host'):
            return self.reply({'error': 'Origin not allowed'}, 403)
        try:
            length = int(self.headers.get('Content-Length', '0'))
            if not 0 < length <= 16384:
                raise ValueError('Invalid request size.')
            payload = json.loads(self.rfile.read(length))
            configure(payload.get('servers'))
            self.reply({'ok': True})
        except (ValueError, TypeError, AttributeError):
            self.reply({'error': 'Enter two different valid Pi-hole URLs and valid settings.'}, 400)
        except OSError:
            self.reply({'error': 'Cannot save settings. Check data volume permissions.'}, 500)

if __name__ == '__main__':
    if len(PASSWORD) < 12:
        raise SystemExit('Set DASHBOARD_PASSWORD to at least 12 characters. Username: admin.')
    CLIENTS = [Pihole(item) for item in load_config()]
    threading.Thread(target=poll_loop, daemon=True).start()
    port = int(os.environ.get('PORT', '8080'))
    print(f'Twinhole listening on http://0.0.0.0:{port}', flush=True)
    ThreadingHTTPServer(('0.0.0.0', port), Handler).serve_forever()
