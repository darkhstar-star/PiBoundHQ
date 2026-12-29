"""Local, read-only health monitoring and bounded SQLite retention."""
import ipaddress
import math
import secrets
import socket
import sqlite3
import struct
import time
from contextlib import closing
from concurrent.futures import ThreadPoolExecutor

RETENTION = 90 * 86400
MAX_UPSTREAMS = 32
# Probe root NS using recursive DNS, not a customer's domain or browsing history.
QUESTION = b'\x00\x00\x02\x00\x01'
LAN = tuple(ipaddress.ip_network(n) for n in ('10.0.0.0/8','172.16.0.0/12','192.168.0.0/16','fc00::/7'))


def endpoint(value):
    if not isinstance(value, str) or not value or len(value) > 253:
        raise ValueError('Invalid resolver')
    host, sep, port = value.strip().rpartition('#')
    if not sep:
        host, port = value.strip(), '53'
    host = host.strip('[]')
    if not host or any(c.isspace() or c in '/#\\@' for c in host):
        raise ValueError('Invalid resolver')
    port = int(port)
    if not 1 <= port <= 65535:
        raise ValueError('Invalid port')
    try:
        host = str(ipaddress.ip_address(host))
    except ValueError:
        host = host.lower().rstrip('.')
    return host, port


def configured_upstreams(payload):
    values = payload.get('config', {}).get('dns', {}).get('upstreams')
    if not isinstance(values, list) or not all(isinstance(v,str) for v in values):
        raise ValueError('Unrecognized upstream configuration')
    return list(dict.fromkeys(values))[:MAX_UPSTREAMS]


def check_response(data, ident):
    if len(data) < 12:
        raise ValueError('Short DNS reply')
    rid, flags, qd, an, _, _ = struct.unpack('!6H', data[:12])
    if rid != ident or not flags & 0x8000 or flags & 0x7800:
        raise ValueError('Unexpected DNS reply')
    if flags & 0x0200:
        return 'truncated'
    if flags & 15:
        return 'rcode ' + str(flags & 15)
    if qd != 1 or data[12:17] != QUESTION or an < 1:
        return 'no answer'
    # Require at least one structurally complete answer RR, not just header counts.
    i = 17
    while i < len(data):
        size = data[i]
        i += 1
        if size == 0:
            break
        if size & 0xc0 == 0xc0:
            i += 1
            if i > len(data):
                raise ValueError('Malformed DNS name')
            break
        if size > 63 or i + size > len(data):
            raise ValueError('Malformed DNS name')
        i += size
    if i + 10 > len(data):
        raise ValueError('Incomplete DNS answer')
    rrtype, rrclass, _, length = struct.unpack('!HHIH', data[i:i+10])
    if i + 10 + length > len(data) or rrtype != 2 or rrclass != 1 or length == 0:
        return 'invalid answer'
    return 'healthy'


def probe(host, port):
    result = {'status':'not tested','latency_ms':None,'checked_at':time.time()}
    try:
        address = ipaddress.ip_address(host)
    except ValueError:
        return result | {'reason':'Hostname not actively probed'}
    if not any(address in net for net in LAN):
        return result | {'reason':'Only private LAN IPs are directly probed; local loopback is not the Pi-hole host'}
    ident = secrets.randbits(16)
    packet = struct.pack('!6H', ident, 0x0100, 1, 0, 0, 0) + QUESTION
    family = socket.AF_INET6 if address.version == 6 else socket.AF_INET
    start = time.monotonic()
    try:
        with socket.socket(family, socket.SOCK_DGRAM) as sock:
            sock.settimeout(1.5)
            sock.connect((host,port))
            sock.send(packet)
            data = sock.recv(4096)
        status = check_response(data,ident)
        if status == 'truncated':
            with socket.socket(family, socket.SOCK_STREAM) as sock:
                sock.settimeout(1.5)
                sock.connect((host,port))
                sock.sendall(struct.pack('!H',len(packet))+packet)
                with sock.makefile('rb') as stream:
                    size = struct.unpack('!H',stream.read(2))[0]
                    status = check_response(stream.read(size),ident)
        return result | {'status':'healthy' if status == 'healthy' else 'failed',
                         'latency_ms':round((time.monotonic()-start)*1000,1), 'reason':status}
    except (OSError,ValueError,struct.error):
        return result | {'status':'failed','reason':'DNS timeout or invalid reply'}


def resolver_rows(configured, observed):
    """Match configured addresses to statistics without inventing unknown counts."""
    rows = {}
    if configured is not None:
        for value in configured:
            try:
                host, port = endpoint(value)
            except ValueError:
                continue
            rows[(host,port)] = {'host':host,'port':port,'configured':True,'queries':None,'name':''}
    for item in observed or []:
        if not isinstance(item,dict) or item.get('ip') in ('cache','blocklist','other') or not item.get('ip'):
            continue
        try:
            host, port = endpoint(str(item['ip'])+'#'+str(item.get('port',53)))
        except (ValueError,TypeError):
            continue
        row = rows.setdefault((host,port), {'host':host,'port':port,'configured':False if configured is not None else None})
        count = item.get('count')
        row.update(queries=count if isinstance(count,int) and count>=0 else None,name=item.get('name') or '',
                   response_ms=number((item.get('statistics') or {}).get('response'),1000))
    return list(rows.values())[:MAX_UPSTREAMS]


def number(value, scale=1):
    if isinstance(value,(int,float)) and math.isfinite(value):
        return round(value*scale,3)
    return None


def read_health(client, snapshot, previous=None):
    result={'name':client.config['name'],'url':client.config['url'],'config_status':'unavailable','rows':[],
            'version':None,'system':None,'gravity':None}
    snapshot=snapshot or {}
    online=bool(snapshot.get('online'))
    values=None
    if online:
        try:
            values=configured_upstreams(client.resource('configured_upstreams',{})['data'])
            result['config_status']='verified'
        except Exception:
            pass
    if values is None:
        if previous and previous.get('config_status') in ('verified','last verified'):
            values=[r['host']+'#'+str(r['port']) for r in previous['rows'] if r.get('configured') is True or r.get('last_configured') is True]
            result['config_status']='last verified'
        else:
            values=client.config.get('expected_upstreams') or None
            if values is not None:
                result['config_status']='manual expectation'
    observed=(snapshot.get('upstreams') or {}).get('upstreams') if online else None
    result['rows']=resolver_rows(values,observed)
    if result['config_status']=='last verified':
        for row in result['rows']:
            row['last_configured']=row.pop('configured')
            row['configured']=None
    if result['config_status']=='manual expectation':
        for row in result['rows']:
            row['expected']=row.pop('configured')
            row['configured']=None
    # Keep optional API failures isolated.
    for field in (('version','system') if online else ()):
        try:
            result[field]=client.resource(field,{})['data']
        except Exception:
            pass
    return result


COMPARE_FIELDS={'lists':('address','type'),'domains':('domain','type','kind'),'groups':('name',),'clients':('client',)}
def compare_resource(a,b,resource):
    fields=COMPARE_FIELDS[resource]
    def collect(payload):
        rows=payload.get(resource)
        if not isinstance(rows,list):
            raise ValueError('Unexpected API format')
        if len(rows)>10000:
            raise ValueError('Too many records for comparison')
        result={}
        for row in rows:
            if not isinstance(row,dict) or not isinstance(row.get(fields[0]),str):
                raise ValueError('Invalid record')
            key=tuple(str(row.get(k,'')) for k in fields)
            result[key]={'key':' · '.join(v for v in key if v),'enabled':row.get('enabled')}
        return result
    left,right=collect(a),collect(b)
    only_a=sorted(left.keys()-right.keys())
    only_b=sorted(right.keys()-left.keys())
    changed=sorted(k for k in left.keys() & right.keys() if left[k]['enabled']!=right[k]['enabled'])
    return {'main_count':len(left),'secondary_count':len(right),'only_main_count':len(only_a),
            'only_secondary_count':len(only_b),'different_count':len(changed),
            'only_main':[left[k] for k in only_a[:100]],'only_secondary':[right[k] for k in only_b[:100]],
            'different':[{'key':left[k]['key'],'main':left[k]['enabled'],'secondary':right[k]['enabled']} for k in changed[:100]]}


class Archive:
    def __init__(self,path):
        self.path=path
    def connect(self):
        self.path.parent.mkdir(parents=True,exist_ok=True)
        conn=sqlite3.connect(self.path,timeout=5)
        conn.execute('CREATE TABLE IF NOT EXISTS samples (ts INTEGER, url TEXT, online INTEGER, total REAL, blocked REAL, cached REAL, latency REAL, clients REAL, PRIMARY KEY(ts,url))')
        conn.execute('CREATE TABLE IF NOT EXISTS resolver_samples (ts INTEGER, resolver TEXT, healthy INTEGER, latency REAL, PRIMARY KEY(ts,resolver))')
        conn.execute('CREATE TABLE IF NOT EXISTS events (ts INTEGER, key TEXT, status TEXT, label TEXT)')
        conn.execute('CREATE INDEX IF NOT EXISTS events_ts ON events(ts)')
        return conn
    def record(self, snapshots, now=None, probes=None):
        now=int(time.time() if now is None else now)
        ts=now//60*60
        with closing(self.connect()) as conn, conn:
            for s in snapshots:
                online=int(bool(s.get('online')))
                q=s.get('summary',{}).get('queries',{}) if online else {}
                conn.execute('INSERT OR REPLACE INTO samples VALUES(?,?,?,?,?,?,?,?)',
                    (ts,s['url'],online,number(q.get('total')),number(q.get('blocked')),number(q.get('cached')),
                     number(s.get('latency_ms')) if online else None,number(s.get('summary',{}).get('clients',{}).get('active')) if online else None))
            for (host,port),health in (probes or {}).items():
                if health['status'] in ('healthy','failed'):
                    key=host+'#'+str(port)
                    good=int(health['status']=='healthy')
                    conn.execute('INSERT OR REPLACE INTO resolver_samples VALUES(?,?,?,?)',(ts,key,good,number(health.get('latency_ms')) if good else None))
            conn.execute('DELETE FROM resolver_samples WHERE ts<?',(now-RETENTION,))
            conn.execute('DELETE FROM samples WHERE ts<?',(now-RETENTION,))
            conn.execute('DELETE FROM events WHERE ts<?',(now-RETENTION,))
    def transitions(self, statuses, now=None):
        now=int(time.time() if now is None else now)
        with closing(self.connect()) as conn, conn:
            for key,status,label in statuses:
                old=conn.execute('SELECT status FROM events WHERE key=? ORDER BY rowid DESC LIMIT 1',(key,)).fetchone()
                if not old or old[0]!=status:
                    conn.execute('INSERT INTO events VALUES(?,?,?,?)',(now,key,status,label))
    def recent(self, keys):
        with closing(self.connect()) as conn:
            rows=conn.execute('SELECT ts,key,status,label FROM events ORDER BY rowid DESC LIMIT 500').fetchall()
        return [dict(zip(('ts','key','status','label'),r)) for r in rows if r[1] in keys][:50]
    def history(self,urls,start,end,step):
        with closing(self.connect()) as conn:
            result=[]
            for url in urls:
                rows=conn.execute('''SELECT (ts / ?) * ? AS bucket, AVG(online), AVG(total), AVG(blocked),
                        AVG(cached),AVG(latency),AVG(clients),COUNT(*) FROM samples
                        WHERE url=? AND ts>=? AND ts<=? GROUP BY bucket ORDER BY bucket''',
                        (step,step,url,start,end)).fetchall()
                result.append({'url':url,'samples':[dict(zip(('ts','availability','total','blocked','cached','latency','clients','count'),r)) for r in rows]})
        return result

    def resolver_history(self, keys, start, end, step):
        with closing(self.connect()) as conn:
            result=[]
            for key in keys:
                rows=conn.execute("""SELECT (ts / ?) * ? AS bucket,AVG(healthy),AVG(latency),COUNT(*)
                    FROM resolver_samples WHERE resolver=? AND ts>=? AND ts<=? GROUP BY bucket ORDER BY bucket""",
                    (step,step,key,start,end)).fetchall()
                result.append({'url':key,'samples':[dict(zip(('ts','availability','latency','count'),r)) for r in rows]})
        return result
