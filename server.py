#!/usr/bin/env python3
"""PiBoundHQ: a dependency-free, read-only Pi-hole v6 dashboard."""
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
from monitoring import Archive, read_health, probe, compare_resource, COMPARE_FIELDS, endpoint, configured_upstreams, RETENTION
from notifications import Mailer
from advanced import Advanced
from synchronization import plan as sync_plan, apply as sync_apply
from agent_setup import validate_bundle, bundle
from maintenance import Maintenance, enabled as maintenance_enabled, logs_enabled as maintenance_logs_enabled, ACTIONS
from admin_auth import AdminAuth
from accounts import Accounts, SESSION_TTL
from operations import Operations
from http.cookies import SimpleCookie, CookieError
from urllib.request import Request, build_opener, HTTPSHandler, ProxyHandler, HTTPRedirectHandler

ROOT = Path(__file__).parent
DATA = Path(os.environ.get('DATA_DIR', ROOT / 'data'))
PASSWORD = os.environ.get('DASHBOARD_PASSWORD', '')
try:
    VIEWERS=json.loads(os.environ.get('TWINHOLE_VIEWERS_JSON') or '{}')
    if not isinstance(VIEWERS,dict) or any(not isinstance(k,str) or not k or k=='admin' or ':' in k or not isinstance(v,str) or len(v)<12 for k,v in VIEWERS.items()):raise ValueError()
except (ValueError,TypeError):raise SystemExit('TWINHOLE_VIEWERS_JSON must map unique non-admin usernames to passwords of at least 12 characters.')
LOCK = threading.RLock()
STATE = {'servers': [], 'updated': None}
CLIENTS = []
POLL_SECONDS = 3
DETAIL_SECONDS = 15
MONITOR = {"servers":[],"events":[],"updated":None,"archive_error":None}
MONITOR_WAKE = threading.Event()
MAILER = None
ALERT_SECONDS = 10
ALERT_WAKE = threading.Event()
ADVANCED = None
ADV_WAKE = threading.Event()
SYNC_LOCK=threading.Lock()
MAINTENANCE=None
ADMIN_AUTH=None
ACCOUNTS=None
OPERATIONS=None

def operations():
    global OPERATIONS
    with LOCK:
        if OPERATIONS is None or OPERATIONS.data!=DATA:OPERATIONS=Operations(DATA)
        return OPERATIONS

def accounts():
    global ACCOUNTS
    with LOCK:
        primary=admin_auth()
        if ACCOUNTS is None or ACCOUNTS.primary is not primary or ACCOUNTS.viewers!=VIEWERS:ACCOUNTS=Accounts(DATA,primary,VIEWERS)
        return ACCOUNTS

def admin_auth():
    global ADMIN_AUTH
    with LOCK:
        if ADMIN_AUTH is None or ADMIN_AUTH.data!=DATA or ADMIN_AUTH.legacy!=PASSWORD:ADMIN_AUTH=AdminAuth(DATA,PASSWORD)
        return ADMIN_AUTH

def maintenance():
    global MAINTENANCE
    with LOCK:
        if MAINTENANCE is None or MAINTENANCE.data!=DATA:MAINTENANCE=Maintenance(DATA)
        return MAINTENANCE

def advanced():
    global ADVANCED
    with LOCK:
        if ADVANCED is None or ADVANCED.data != DATA: ADVANCED=Advanced(DATA)
        return ADVANCED

def advanced_loop():
    while True:
        ADV_WAKE.clear()
        try:
            with LOCK:
                clients=CLIENTS[:]; monitor=json.loads(json.dumps(MONITOR)); snapshots=json.loads(json.dumps(STATE["servers"]))
            try:advanced().run(clients,monitor,snapshots)
            except Exception:print("Infrastructure round failed; operational checks continue",flush=True)
            checks=operations().run(clients,monitor,snapshots)
            a=advanced()
            from contextlib import closing
            with closing(a.db()) as db,db:a.reconcile(db,checks,time.time())
            a.deliver()
        except Exception:
            print("Advanced monitoring round failed; retrying",flush=True)
        ADV_WAKE.wait(60)

def mailer():
    global MAILER
    with LOCK:
        if MAILER is None or MAILER.data != DATA:
            MAILER=Mailer(DATA)
        return MAILER

def alert_checks(clients, prior, settings):
    """Fast active checks, independent from slow overview/API enumeration."""
    checks=[]
    targets={}
    def api_check(client):
        url=client.config['url']
        name=client.config['name']
        results=[]
        try:
            client.get('stats/summary')
            results.append((url+'|api','healthy',name+' API'))
        except Exception:
            return [(url+'|api','offline',name+' API'),(url+'|blocking','not tested',name+' blocking')],None
        if settings['blocking_alerts']:
            try:
                status=client.get('dns/blocking').get('blocking')
                results.append((url+'|blocking',status if status in ('enabled','disabled') else 'not tested',name+' blocking'))
            except Exception:
                results.append((url+'|blocking','not tested',name+' blocking'))
        discovered=None
        if settings['dns_alerts'] and not prior.get(url,{}).get('rows'):
            try:
                discovered=configured_upstreams(client.resource('configured_upstreams',{})['data'])
            except Exception:
                pass
        return results,discovered
    # Explicit addresses are monitored regardless of API availability or config discovery.
    for client in clients:
        url=client.config['url']
        for value in client.config.get('expected_upstreams',[]):
            try:
                pair=endpoint(value)
                targets[pair]=pair[0]+'#'+str(pair[1])+' DNS'
            except ValueError:
                pass
        for row in prior.get(url,{}).get('rows',[]):
            pair=(row['host'],row['port'])
            targets[pair]=pair[0]+'#'+str(pair[1])+' DNS'
    with concurrent.futures.ThreadPoolExecutor(max_workers=8) as pool:
        # Start DNS probes immediately; API requests can wait behind other API calls.
        dns_jobs={pair:pool.submit(probe,*pair) for pair in targets} if settings['dns_alerts'] else {}
        direct_jobs={}
        if settings['dns_alerts']:
            for client in clients:
                if client.config.get('dns_target'):
                    pair=endpoint(client.config['dns_target'])
                    direct_jobs[client.config['url']]=(pair,dns_jobs.get(pair) or pool.submit(probe,*pair),client.config['name'])
        api_jobs=[pool.submit(api_check,c) for c in clients] if settings['api_alerts'] or settings['blocking_alerts'] or settings['dns_alerts'] else []
        for job in api_jobs:
            result,discovered=job.result()
            checks.extend(result)
            for value in discovered or []:
                try:
                    pair=endpoint(value)
                except ValueError:
                    continue
                if pair not in dns_jobs:
                    targets[pair]=pair[0]+'#'+str(pair[1])+' DNS'
                    dns_jobs[pair]=pool.submit(probe,*pair)
        for pair,job in dns_jobs.items():
            checks.append(('dns|'+pair[0]+'#'+str(pair[1]),job.result()['status'],targets[pair]))
        for url,(pair,job,name) in direct_jobs.items():
            checks.append(('dns|pihole|'+url,job.result()['status'],name+' DNS service '+pair[0]+'#'+str(pair[1])))
    return checks

def mail_loop():
    while True:
        ALERT_WAKE.clear()
        try:
            m=mailer()
            settings=m.public()
            if settings['enabled']:
                with LOCK:
                    clients=CLIENTS[:]
                    prior={s['url']:s for s in MONITOR['servers']}
                checks=alert_checks(clients,prior,settings)
                with LOCK:
                    current=clients==CLIENTS
                if current:
                    muted=[c.config["url"] for c in clients if operations().muted(c.config["url"])]
                    m.evaluate([(k,s,l) for k,s,l in checks if not any(k in (u+"|api",u+"|blocking","dns|pihole|"+u) for u in muted)])
            else:
                m.evaluate([])
        except Exception:
            try:mailer().worker_error()
            except Exception:pass
        ALERT_WAKE.wait(ALERT_SECONDS)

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

    def create_record(self,path,payload):
        if path not in ("groups","lists","clients","domains/allow/exact","domains/allow/regex","domains/deny/exact","domains/deny/regex"):
            raise ValueError("Unsupported write path")
        if os.environ.get("TWINHOLE_ENABLE_WRITES")!="1":raise ValueError("Write access disabled")
        with self.api_lock:
            if not self.sid:self.authenticate()
            result=self.request(path,payload)
            self.cache.clear()
            return result

    def maintenance_request(self,path,payload):
        if path not in {v[0] for v in ACTIONS.values()} or not maintenance_enabled():raise ValueError('Maintenance disabled or unsupported action.')
        with self.api_lock:
            if not self.sid:self.authenticate()
            # POST only, no redirect, no mutation retries. Gravity can stream text.
            headers={'Accept':'application/json, text/plain','Content-Type':'application/json','X-FTL-SID':self.sid or ''}
            req=Request(self.config['url']+'/api/'+path,data=json.dumps(payload or {}).encode(),headers=headers,method='POST')
            with self.opener.open(req,timeout=300 if path=='action/gravity' else 15) as response:
                raw=response.read(8*1024*1024+1)
                if len(raw)>8*1024*1024:raise ValueError('Excessive response')
                if response.headers.get('Content-Type','').startswith('application/json') and raw:
                    result=json.loads(raw)
                    if isinstance(result,dict) and result.get('error'):raise ValueError('API returned error')
            self.cache.clear()
            if path=='action/restartdns':self.sid=None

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
    if not isinstance(items, list) or not 1 <= len(items) <= 4:
        raise ValueError('Configure one to four Pi-holes.')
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
        prior=next((x for x in previous if x.get('url')==raw),{})
        password = item.get('password')
        if password is None:
            password = prior.get('password','')
        if not isinstance(password, str) or len(password) > 1024:
            raise ValueError('Invalid app password.')
        expected=item.get('expected_upstreams',prior.get('expected_upstreams',[]))
        if not isinstance(expected,list) or len(expected)>16:
            raise ValueError('Invalid expected upstreams')
        for value in expected:
            endpoint(value)
        dns_target=item.get('dns_target',prior.get('dns_target',''))
        if not isinstance(dns_target,str):
            raise ValueError('Invalid Pi-hole DNS target')
        if dns_target:
            endpoint(dns_target)
        result.append({'name': name, 'url': raw, 'password': password, 'insecure_tls': item.get('insecure_tls') is True,
                       'expected_upstreams':expected,'dns_target':dns_target})
    if len({x['url'] for x in result})!=len(result):
        raise ValueError('Every Pi-hole URL must be different.')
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
        # Remap agent source indices by URL, detach removed sources rather than misattribute paths.
        if previous:
            advanced().remap_sources([x['url'] for x in previous],[x['url'] for x in config])
        CLIENTS = [Pihole(item) for item in config]
        STATE.update(servers=[], updated=None)
        MONITOR.update(servers=[],events=[],updated=None,archive_error=None)
    WAKE.set()
    MONITOR_WAKE.set()
    ALERT_WAKE.set()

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

def monitor_once():
    with LOCK:
        clients=CLIENTS[:]
        snapshots=json.loads(json.dumps(STATE['servers']))
        previous={s['url']:s for s in MONITOR['servers']}
    if not clients or not snapshots:
        return
    by_url={s['url']:s for s in snapshots}
    with concurrent.futures.ThreadPoolExecutor(max_workers=2) as pool:
        servers=list(pool.map(lambda c:read_health(c,by_url.get(c.config['url']),previous.get(c.config['url'])),clients))
    # A shared probe per resolver, regardless of which Pi-hole lists it.
    pairs=set((row['host'],row['port']) for server in servers for row in server['rows'])
    direct={}
    for client in clients:
        if client.config.get('dns_target'):
            pair=endpoint(client.config['dns_target'])
            direct[client.config['url']]=pair
            pairs.add(pair)
    pairs=sorted(pairs)
    with concurrent.futures.ThreadPoolExecutor(max_workers=8) as pool:
        health=dict(zip(pairs,pool.map(lambda pair:probe(*pair),pairs)))
    statuses=[]
    for server in servers:
        s=by_url.get(server['url'],{})
        if 'online' in s and time.time()-s.get('checked_at',0)<90:
            statuses.append((server['url']+'|api','healthy' if s['online'] else 'offline',server['name']+' API'))
        if s.get('online') and time.time()-s.get('checked_at',0)<90 and s.get('blocking',{}).get('blocking') in ('enabled','disabled'):
            statuses.append((server['url']+'|blocking',s['blocking']['blocking'],server['name']+' blocking'))
        if server['url'] in direct:
            target=direct[server['url']]
            check=health[target]
            server['direct_dns']={'host':target[0],'port':target[1],'health':check}
            if check['status'] in ('healthy','failed'):
                statuses.append(('dns|pihole|'+server['url'],check['status'],server['name']+' DNS service '+target[0]+'#'+str(target[1])))
        for row in server['rows']:
            row['health']=health[(row['host'],row['port'])]
            if row['health']['status']!='not tested':
                statuses.append(('dns|'+row['host']+'#'+str(row['port']),row['health']['status'],row['host']+'#'+str(row['port'])+' DNS'))
    with LOCK:
        if clients!=CLIENTS:
            return
        archive=Archive(DATA/'monitor.sqlite3')
        error=None
        events=[]
        try:
            archive.record([s for s in snapshots if time.time()-s.get('checked_at',0)<90],probes=health)
            archive.transitions(statuses)
            events=archive.recent({key for key,_,_ in statuses})
        except Exception:
            error='Local history storage unavailable. Check /data permissions and disk space.'
        MONITOR.update(servers=servers,events=events,updated=time.time(),archive_error=error)

def monitor_loop():
    while True:
        MONITOR_WAKE.clear()
        try:
            monitor_once()
        except Exception:
            with LOCK:
                MONITOR['archive_error']='Health check interrupted; retrying.'
        MONITOR_WAKE.wait(30)

class Handler(BaseHTTPRequestHandler):
    def log_message(self, *_):
        pass

    def cookie_token(self):
        try:return SimpleCookie(self.headers.get('Cookie','')).get('pibound_session').value
        except (AttributeError,ValueError,CookieError):return ''

    def authorized(self):
        token=self.cookie_token()
        if token:
            identity=accounts().session(token)
            if identity:self.username,self.role=identity;return True
        # Browser sessions take precedence; a logged-out browser cannot silently use cached Basic credentials.
        if not token and 'pibound_logged_out=1' not in self.headers.get('Cookie',''):
            try:
                scheme, encoded = self.headers.get('Authorization', '').split(' ', 1)
                user, password = base64.b64decode(encoded, validate=True).decode().split(':', 1)
                role=accounts().basic(user,password) if scheme.lower()=='basic' else None
                if role:self.username,self.role=user,role;return True
            except (ValueError,UnicodeError):pass
        self.send_response(401)
        if 'text/html' not in self.headers.get('Accept','') and not token and 'pibound_logged_out=1' not in self.headers.get('Cookie',''):
            self.send_header('WWW-Authenticate', 'Basic realm="TwinHole", charset="UTF-8"')
        self.send_header('Cache-Control', 'no-store')
        self.end_headers()
        return False

    def session_cookie(self,token):
        secure='; Secure' if os.environ.get('TWINHOLE_COOKIE_SECURE')=='1' else ''
        self.extra_headers=[('Set-Cookie','pibound_session='+token+'; Path=/; HttpOnly; SameSite=Strict; Max-Age='+str(SESSION_TTL if token else 0)+secure),
                            ('Set-Cookie','pibound_logged_out=1; Path=/; HttpOnly; SameSite=Strict; Max-Age='+str(0 if token else SESSION_TTL)+secure)]

    def json_payload(self,maximum=16384):
        if self.headers.get('Content-Type','').split(';')[0]!='application/json':raise ValueError('JSON required.')
        origin=self.headers.get('Origin')
        if origin and urlsplit(origin).netloc!=self.headers.get('Host'):raise ValueError('Origin not allowed.')
        n=int(self.headers.get('Content-Length','0'))
        if not 0<n<=maximum:raise ValueError('Invalid request size.')
        value=json.loads(self.rfile.read(n))
        if not isinstance(value,dict):raise ValueError('Invalid request.')
        return value

    def reply(self, payload, status=200, content_type='application/json'):
        body = json.dumps(payload).encode() if content_type == 'application/json' else payload
        self.send_response(status)
        self.send_header('Content-Type', content_type)
        self.send_header('Content-Length', str(len(body)))
        self.send_header('Cache-Control', 'no-store')
        self.send_header('X-Content-Type-Options', 'nosniff')
        self.send_header('X-Frame-Options', 'DENY')
        self.send_header('Content-Security-Policy', "default-src 'self'; script-src 'self'; style-src 'self'; img-src 'self' data:; connect-src 'self'; frame-ancestors 'none'; base-uri 'none'; form-action 'self'")
        for key,value in getattr(self,'extra_headers',[]):self.send_header(key,value)
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        path = urlsplit(self.path).path
        if path == '/healthz':
            return self.reply({'ok': True})
        if path in ('/healthz/dns','/healthz/redundancy'):
            if path=='/healthz/dns':
                with LOCK:current=MONITOR.copy()
                now=time.time()
                checks=[s.get('direct_dns',{}).get('health',{}) for s in current['servers']]
                ok=any(h.get('status')=='healthy' and now-h.get('checked_at',0)<120 for h in checks)
            else:
                status=ADVANCED.state if ADVANCED is not None else {}
                ok=bool(status.get('updated') and time.time()-status['updated']<240 and status.get('redundancy')=='healthy')
            return self.reply({'ok':ok},200 if ok else 503)
        if not admin_auth().ready():
            setup_assets={'/':('setup.html','text/html; charset=utf-8'),'/setup.js':('setup.js','text/javascript; charset=utf-8'),'/style.css':('style.css','text/css; charset=utf-8')}
            if path in setup_assets:
                name,mime=setup_assets[path]
                return self.reply((ROOT/'static'/name).read_bytes(),content_type=mime)
            return self.reply({'error':'Complete initial administrator setup first.'},403)
        if path in ('/login','/login.js'):
            name,mime=('login.html','text/html; charset=utf-8') if path=='/login' else ('login.js','text/javascript; charset=utf-8')
            return self.reply((ROOT/'static'/name).read_bytes(),content_type=mime)
        if path=='/style.css':
            return self.reply((ROOT/'static/style.css').read_bytes(),content_type='text/css; charset=utf-8')
        if path=='/' and 'text/html' in self.headers.get('Accept','') and not accounts().session(self.cookie_token()):
            return self.reply((ROOT/'static/login.html').read_bytes(),content_type='text/html; charset=utf-8')
        if not self.authorized():
            return
        if path=='/api/operations':
            data=operations().snapshot()
            if self.role=='viewer':data.pop('settings',None)
            return self.reply(data)
        if path=='/operations.js':return self.reply((ROOT/'static/operations.js').read_bytes(),content_type='text/javascript; charset=utf-8')
        if path=='/api/profile':return self.reply(accounts().profile(self.username))
        if path=='/api/accounts':
            if self.role!='admin':return self.reply({'error':'Administrator required'},403)
            return self.reply({'users':accounts().list()})
        if path=='/profile.js':return self.reply((ROOT/'static/profile.js').read_bytes(),content_type='text/javascript; charset=utf-8')
        if getattr(self,'role','admin')=='viewer' and path in ('/api/advanced/backup','/api/notifications','/api/config'):
            return self.reply({'error':'Administrator required'},403)
        if path == '/metrics':
            def label(v):return str(v).replace(chr(92),chr(92)*2).replace(chr(34),chr(92)+chr(34)).replace(chr(10),chr(92)+'n')
            lines=['# TYPE twinhole_pihole_api_up gauge']
            with LOCK:current=STATE.copy()
            for row in current['servers']:
                if current['updated'] and time.time()-current['updated']<90:
                    lines.append('twinhole_pihole_api_up{server="'+label(row['name'])+'"} '+str(int(row.get('online',False))))
            a=advanced();snapshot=a.state.copy()
            if snapshot.get('updated') and time.time()-snapshot['updated']<240:
                for row in snapshot.get('resolvers',[]):
                    val=row['benchmark'].get('p95')
                    if isinstance(val,(int,float)):lines.append('twinhole_resolver_p95_milliseconds{resolver="'+label(row['target'])+'"} '+str(val))
                for row in snapshot.get('agents',[]):
                    lines.append('twinhole_agent_up{agent="'+label(row['id'])+'"} '+str(int(row['fresh'])))
            return self.reply(('\n'.join(lines)+'\n').encode(),content_type='text/plain; version=0.0.4; charset=utf-8')
        if path == '/api/advanced':
            result=advanced().snapshot()
            if getattr(self,'role','admin')=='viewer':result['settings']={'enabled':result['settings']['enabled'],'agents':[]};result['backups']=[]
            return self.reply(result)
        if path == '/api/advanced/history':
            try:return self.reply({'samples':advanced().history(int(parse_qs(urlsplit(self.path).query).get('days',['1'])[0]))})
            except (ValueError,TypeError):return self.reply({'error':'Invalid history range'},400)
        if path == '/api/advanced/backup':
            name=parse_qs(urlsplit(self.path).query).get('name',[''])[0]
            if name not in [p['filename'] for p in advanced().backups()]:return self.reply({'error':'Backup not found'},404)
            return self.reply(json.loads((DATA/'backups'/name).read_text()))
        if path == '/api/maintenance':
            if self.role!='admin':return self.reply({'error':'Administrator required'},403)
            return self.reply(maintenance().snapshot())
        if path == '/api/notifications':
            try:
                return self.reply(mailer().public())
            except Exception:
                return self.reply({'error':'Unable to read SMTP settings. Check the data volume.'},503)
        if path == '/api/monitor':
            with LOCK:
                monitor=json.loads(json.dumps(MONITOR))
            return self.reply(redact(monitor))
        if path == '/api/monitor/history':
            try:
                query=parse_qs(urlsplit(self.path).query)
                now=int(time.time())
                days=int(query.get('days',['1'])[0])
                if days not in (1,7,30,90):
                    raise ValueError()
                start=int(query.get('from',[now-days*86400])[0])
                end=int(query.get('until',[now])[0])
                if start<now-RETENTION-60 or end>now+60 or start>=end or end-start>RETENTION:
                    raise ValueError()
                step=max(60,((end-start)//240//60+1)*60)
                with LOCK:
                    urls=[c.config['url'] for c in CLIENTS]
                    keys=sorted({r['host']+'#'+str(r['port']) for s in MONITOR['servers'] for r in s['rows']})[:16]
                archive=Archive(DATA/'monitor.sqlite3')
                return self.reply({'from':start,'until':end,'step':step,'series':archive.history(urls,start,end,step),
                                   'resolver_series':archive.resolver_history(keys,start,end,step)})
            except (TypeError,ValueError):
                return self.reply({'error':'Choose a valid range within 90 days.'},400)
            except Exception:
                return self.reply({'error':'Local history storage unavailable.'},503)
        if path == '/api/monitor/compare':
            with LOCK:
                clients=CLIENTS[:]
            try:
                q=parse_qs(urlsplit(self.path).query);source=int(q.get('source',['0'])[0]);target=int(q.get('target',['1'])[0])
                if source==target or not 0<=source<len(clients) or not 0<=target<len(clients):raise ValueError()
            except (ValueError,TypeError):return self.reply({'error':'Select two different configured Pi-holes.'},400)
            all_clients=clients;clients=[clients[source],clients[target]]
            comparisons={}
            for resource in COMPARE_FIELDS:
                try:
                    with concurrent.futures.ThreadPoolExecutor(max_workers=2) as pool:
                        data=list(pool.map(lambda c:c.resource(resource,{})['data'],clients))
                    comparisons[resource]=compare_resource(*data,resource)
                except Exception:
                    comparisons[resource]={'error':'One or both Pi-holes did not return comparable data.'}
            with LOCK:
                if all_clients!=CLIENTS:
                    return self.reply({'error':'Connections changed during comparison. Retry.'},409)
            return self.reply({'names':[c.config['name'] for c in clients],'checked_at':time.time(),'comparisons':comparisons})
        if path == '/api/resources':
            return self.reply({'resources': [{'id': key, 'title': value[0], 'rows_key': value[2], 'group': value[3]} for key, value in RESOURCES.items()], 'version': '4.2.0'})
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
            return self.reply({'servers': safe,'permissions':{'synchronization':os.environ.get('TWINHOLE_ENABLE_WRITES')=='1','maintenance':maintenance_enabled(),'log_flush':maintenance_logs_enabled()},'admin_password_source':'stored' if admin_auth().record else 'environment'})
        if path == '/api/stats':
            with LOCK:
                state = json.loads(json.dumps(STATE))
                state['configured'] = 1 <= len(CLIENTS) <= 4
                state['connections']=[{'name':c.config['name'],'url':c.config['url'],'dns_target':c.config.get('dns_target','')} for c in CLIENTS]
                state['role']=getattr(self,'role','admin')
                state['writes_enabled']=state['role']=='admin' and os.environ.get('TWINHOLE_ENABLE_WRITES')=='1'
                state['maintenance_enabled']=state['role']=='admin' and maintenance_enabled()
                state['log_flush_enabled']=state['role']=='admin' and maintenance_logs_enabled()
                if ADVANCED is not None:
                    a=ADVANCED.state;state['infrastructure']={'status':a.get('redundancy','unknown') if a.get('updated') and time.time()-a['updated']<240 else 'unknown','updated':a.get('updated')}
            return self.reply(redact(state))
        files = {'/': ('index.html', 'text/html; charset=utf-8'), '/health.js': ('health.js', 'text/javascript; charset=utf-8'), '/explorer.js': ('explorer.js', 'text/javascript; charset=utf-8'), '/app.js': ('app.js', 'text/javascript; charset=utf-8'), '/monitor.js': ('monitor.js','text/javascript; charset=utf-8'), '/advanced.js': ('advanced.js','text/javascript; charset=utf-8'), '/maintenance.js': ('maintenance.js','text/javascript; charset=utf-8'), '/style.css': ('style.css', 'text/css; charset=utf-8')}
        if path in files:
            name, mime = files[path]
            return self.reply((ROOT / 'static' / name).read_bytes(), content_type=mime)
        self.reply({'error': 'Not found'}, 404)

    def do_POST(self):
        if self.path=='/api/setup':
            if admin_auth().ready():return self.reply({'error':'Initial setup is already complete.'},409)
            if self.headers.get('Content-Type','').split(';')[0]!='application/json':return self.reply({'error':'JSON required'},415)
            origin=self.headers.get('Origin')
            if origin and urlsplit(origin).netloc!=self.headers.get('Host'):return self.reply({'error':'Origin not allowed'},403)
            try:
                n=int(self.headers.get('Content-Length','0'))
                if not 0<n<=4096:raise ValueError('Invalid request size.')
                p=json.loads(self.rfile.read(n))
                admin_auth().enroll(p.get('code'),p.get('password'),p.get('confirmation'))
                return self.reply({'ok':True},201)
            except (ValueError,TypeError,AttributeError) as e:return self.reply({'error':str(e)},400)
            except OSError:return self.reply({'error':'Cannot store admin credentials. Check the data volume.'},503)
        if not admin_auth().ready():return self.reply({'error':'Complete initial administrator setup first.'},403)
        if self.path=='/api/agent/report':
            try:
                auth=self.headers.get('Authorization',''); ident=self.headers.get('X-Agent-ID','')
                length=int(self.headers.get('Content-Length','0'))
                if not auth.startswith('Bearer ') or not 0<length<=32768:return self.reply({'error':'Invalid report'},400)
                payload=json.loads(self.rfile.read(length))
                if not advanced().ingest(ident,auth[7:],payload):return self.reply({'error':'Unauthorized agent'},401)
                return self.reply({'ok':True})
            except (ValueError,TypeError,AttributeError):return self.reply({'error':'Invalid report'},400)
            except OSError:return self.reply({'error':'Storage unavailable'},503)
        if self.path=='/api/login':
            try:
                p=self.json_payload(4096)
                token=accounts().login(p.get('username'),p.get('password'),p.get('otp'),getattr(self,'client_address',('local',))[0])
                self.session_cookie(token);return self.reply({'ok':True})
            except (ValueError,TypeError):return self.reply({'error':'Sign-in failed. Check credentials and OTP or wait after repeated attempts.'},401)
        if not self.authorized():
            return
        if self.path=='/api/operations':
            if self.role!='admin':return self.reply({'error':'Administrator required'},403)
            try:
                p=self.json_payload()
                with LOCK:urls=[c.config['url'] for c in CLIENTS]
                return self.reply(operations().update(p,urls))
            except (ValueError,TypeError,KeyError) as e:return self.reply({'error':str(e)},400)
        if self.path.startswith('/api/profile/') or self.path.startswith('/api/accounts/'):
            try:
                p=self.json_payload();a=accounts();action=self.path.rsplit('/',1)[1]
                if self.path.startswith('/api/accounts/'):
                    if self.role!='admin':return self.reply({'error':'Administrator required'},403)
                    if not a.password_ok(self.username,p.get('current')):raise ValueError('Your current password is required.')
                    if action=='create':a.create(p.get('username'),p.get('role'),p.get('password'),p.get('confirmation'))
                    elif action=='remove':a.remove(p.get('username'),self.username)
                    else:return self.reply({'error':'Not found'},404)
                    return self.reply({'users':a.list()})
                if action=='logout':a.logout(self.cookie_token());self.session_cookie('')
                elif action=='password':a.change_password(self.username,p.get('current'),p.get('password'),p.get('confirmation'));self.session_cookie('')
                elif action=='otp-begin':return self.reply({'secret':a.begin_otp(self.username,p.get('current'))})
                elif action=='otp-confirm':
                    codes=a.confirm_otp(self.username,p.get('code'));self.session_cookie('');return self.reply({'recovery_codes':codes})
                elif action=='otp-disable':a.disable_otp(self.username,p.get('current'),p.get('code'));self.session_cookie('')
                else:return self.reply({'error':'Not found'},404)
                return self.reply({'ok':True})
            except (ValueError,TypeError,KeyError) as e:return self.reply({'error':str(e)},400)
            except OSError:return self.reply({'error':'Cannot save account settings.'},503)
        if getattr(self,'role','admin')!='admin':return self.reply({'error':'Administrator required'},403)
        if self.path not in ('/api/config','/api/notifications','/api/notifications/test','/api/sync/preview','/api/sync/apply','/api/advanced/settings','/api/advanced/agent','/api/advanced/ack','/api/advanced/backup','/api/advanced/test','/api/advanced/refresh','/api/maintenance/start','/api/admin/password'):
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
            if self.path=='/api/admin/password':
                try:
                    
                    if self.username!='admin':return self.reply({'error':'Use your own profile to change passwords.'},403)
                    accounts().change_password('admin',payload.get('current'),payload.get('password'),payload.get('confirmation'))
                    self.session_cookie('')
                    return self.reply({'ok':True})
                except ValueError as exc:return self.reply({'error':str(exc)},400)
            if self.path=='/api/maintenance/start':
                try:
                    with LOCK:clients=CLIENTS[:];result=maintenance().start(payload,clients,SYNC_LOCK,lambda:(WAKE.set(),MONITOR_WAKE.set(),ADV_WAKE.set()))
                    return self.reply(result,202)
                except ValueError as exc:return self.reply({'error':str(exc)},400)
            if self.path.startswith('/api/sync/'):
                try:
                    source=payload.get('source')
                    target=payload.get('target',1-source if type(source) is int else None)
                    with LOCK:clients=CLIENTS[:]
                    if type(source) is not int or type(target) is not int or source==target or not 0<=source<len(clients) or not 0<=target<len(clients):raise ValueError('Select two distinct connected Pi-holes.')
                    # Avoid cached configuration in preview and applying.
                    for client in clients:
                        with client.api_lock:client.cache.clear()
                    if self.path.endswith('/preview'):
                        result=sync_plan(clients[source],clients[target])
                        result['writes_enabled']=os.environ.get('TWINHOLE_ENABLE_WRITES')=='1'
                    else:
                        if os.environ.get('TWINHOLE_ENABLE_WRITES')!='1' or payload.get('confirm')!='ADD':raise ValueError('Enable write access and confirm ADD.')
                        with SYNC_LOCK:
                            with LOCK:
                                if clients!=CLIENTS:raise ValueError('Connections changed. Preview again.')
                            for client in clients:
                                with client.api_lock:client.cache.clear()
                            result=sync_apply(clients[source],clients[target],payload.get('digest'),lambda:advanced().backup(clients))
                    return self.reply(result)
                except (ValueError,TypeError,KeyError) as exc:return self.reply({'error':str(exc)},400)
                except Exception:return self.reply({'error':'Configuration unavailable or Pi-hole rejected the request.'},502)
            if self.path.startswith('/api/advanced/'):
                a=advanced(); action=self.path.rsplit('/',1)[1]
                try:
                    if action=='settings':result=a.update(payload)
                    elif action=='agent':
                        setup=None
                        if payload.get('bundle') is True and not payload.get('remove'):
                            with LOCK:
                                configs=[c.config for c in CLIENTS]
                            source=payload.get('source')
                            defaults=configs[source].get('expected_upstreams',[]) if type(source) is int and 0<=source<len(configs) else []
                            setup=validate_bundle(payload,defaults)
                        if not payload.get('remove') and payload.get('source') is not None:
                            with LOCK:
                                if type(payload['source']) is not int or not 0<=payload['source']<len(CLIENTS):raise ValueError('Select a connected Pi-hole.')
                        result=a.agent_action(payload)
                        if setup is not None:result['bundle']=bundle(setup,result['id'],result['token'])
                    elif action=='ack':a.acknowledge(payload['id']);result={'ok':True}
                    elif action=='backup':
                        with LOCK:clients=CLIENTS[:]
                        result=a.backup(clients)
                    elif action=='test':
                        ok=a.deliver(test=True);return self.reply({'ok':ok,'error':None if ok else 'Webhook delivery failed'},200 if ok else 502)
                    else:result={'ok':True}
                    ADV_WAKE.set();return self.reply(result)
                except (ValueError,TypeError,KeyError) as exc:return self.reply({'error':str(exc)},400)
            if self.path=='/api/notifications':
                try:
                    result=mailer().update(payload)
                    ALERT_WAKE.set()
                    return self.reply(result)
                except ValueError as exc:
                    return self.reply({'error':str(exc)},400)
            if self.path=='/api/notifications/test':
                try:
                    ok=mailer().test()
                    status=mailer().public()['delivery']
                    return self.reply({'ok':ok,'delivery':status,'error':status['last_error'] if not ok else None},200 if ok else 502)
                except ValueError as exc:
                    return self.reply({'error':str(exc)},400)
            if not SYNC_LOCK.acquire(blocking=False):return self.reply({'error':'Maintenance or synchronization is running. Try again later.'},409)
            try:configure(payload.get('servers'))
            finally:SYNC_LOCK.release()
            self.reply({'ok': True})
        except (ValueError, TypeError, AttributeError):
            self.reply({'error': 'Enter one to four distinct valid Pi-hole URLs and valid settings.'}, 400)
        except OSError:
            self.reply({'error': 'Cannot save settings. Check data volume permissions.'}, 500)

if __name__ == '__main__':
    try:
        auth=admin_auth()
        code=auth.setup_code()
        if code:print('PiBoundHQ first-run setup code (private): '+code,flush=True)
    except (ValueError,OSError) as exc:raise SystemExit('Cannot initialize administrator credentials: '+str(exc))
    CLIENTS = [Pihole(item) for item in load_config()]
    threading.Thread(target=poll_loop, daemon=True).start()
    threading.Thread(target=monitor_loop,daemon=True).start()
    threading.Thread(target=mail_loop,daemon=True).start()
    threading.Thread(target=advanced_loop,daemon=True).start()
    port = int(os.environ.get('PORT', '8080'))
    print(f'PiBoundHQ listening on http://0.0.0.0:{port}', flush=True)
    ThreadingHTTPServer(('0.0.0.0', port), Handler).serve_forever()
