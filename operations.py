"""Operational availability, explicit dual-stack DNS checks and maintenance."""
import ipaddress
import json
import re
import secrets
import sqlite3
import time
import threading
from contextlib import closing
from pathlib import Path
from urllib.parse import urlsplit
from urllib.request import Request, build_opener, ProxyHandler
from concurrent.futures import ThreadPoolExecutor
from monitoring import probe, endpoint, LAN
from dnschecks import query
from advanced import NoRedirect, finite
from admin_auth import atomic_write

DEFAULT={'recursion':False,'temperature':80,'ram':90,'disk':90,'heartbeat':'','targets':{},'windows':{}}
DAYS=(1,7,30)

def target(value,family):
    if not value:return ''
    host,port=endpoint(value);ip=ipaddress.ip_address(host)
    if ip.version!=family or not any(ip in n for n in LAN):raise ValueError('Enter an IPv4 or IPv6 private LAN listener and optional #port.')
    return ('['+host+']' if family==6 else host)+'#'+str(port)

def recursion(host,port):
    # A randomized label avoids ordinary positive cache hits. NXDOMAIN can still
    # be synthesized from validated negative cache, so this is not proof of cold recursion.
    result=query(host,port,'pibound-'+secrets.token_hex(12)+'.example.com')
    return 'healthy' if result and result['rcode']==3 else 'failed' if result else 'failed'

def percent(row):
    if not isinstance(row,dict):return None
    used,total=row.get('used'),row.get('total')
    if finite(used) and finite(total) and total>0 and 0<=used<=total:return round(100*used/total,1)
    return None

def hardware(system,sensors):
    sys=system.get('system',{}) if isinstance(system,dict) else {}
    ram=percent(sys.get('memory',{}).get('ram',{}))
    disk=percent(sys.get('disk',{}))
    raw=sensors.get('sensors',{}) if isinstance(sensors,dict) else {}
    temp=raw.get('cpu_temp') if isinstance(raw,dict) else None
    if not finite(temp) or not -30<=temp<=150:temp=None
    return {'temperature':temp,'ram':ram,'disk':disk}

class Operations:
    def __init__(self,data):
        self.data=Path(data);self.path=self.data/'operations.json';self.lock=threading.RLock()
        self.cfg=DEFAULT| (json.loads(self.path.read_text()) if self.path.exists() else {})
        self.state={'updated':None,'servers':[],'heartbeat_ok':None}
    def public(self):
        with self.lock:return {k:v for k,v in self.cfg.items() if k!='heartbeat'}|{'has_heartbeat':bool(self.cfg['heartbeat'])}
    def update(self,p,urls):
        with self.lock:
            c=dict(self.cfg)
            if 'recursion' in p:c['recursion']=p['recursion'] is True
            for key,limit in [('temperature',120),('ram',100),('disk',100)]:
                if key in p:
                    v=p[key]
                    if type(v) is not int or not 0<=v<=limit:raise ValueError('Invalid hardware threshold.')
                    c[key]=v
            if p.get('clear_heartbeat'):c['heartbeat']=''
            elif p.get('heartbeat'):
                v=p['heartbeat'];u=urlsplit(v)
                if u.scheme!='https' or not u.hostname or u.username or u.password or u.fragment or len(v)>2048:raise ValueError('Use an HTTPS push monitor URL.')
                c['heartbeat']=v
            if 'server' in p:
                u=p['server']
                if u not in urls:raise ValueError('Select a configured server.')
                if 'ipv4' in p or 'ipv6' in p:
                    t=dict(c['targets']);t[u]={f:target(p.get(f,''),n) for f,n in [('ipv4',4),('ipv6',6)]};c['targets']=t
                if 'maintenance_minutes' in p:
                    m=p['maintenance_minutes']
                    if type(m) is not int or not 0<=m<=1440:raise ValueError('Use 0–1440 minutes.')
                    w=dict(c['windows']);w[u]=time.time()+m*60 if m else 0;c['windows']=w
            c['targets']={k:v for k,v in c['targets'].items() if k in urls}
            c['windows']={k:v for k,v in c['windows'].items() if k in urls}
            atomic_write(self.path,json.dumps(c));self.cfg=c
            return self.public()
    def muted(self,url,now=None):
        with self.lock:return self.cfg['windows'].get(url,0)>(time.time() if now is None else now)
    def db(self):
        self.data.mkdir(parents=True,exist_ok=True)
        c=sqlite3.connect(self.data/'operations.sqlite3',timeout=5)
        c.execute('CREATE TABLE IF NOT EXISTS samples(ts INTEGER,url TEXT,metric TEXT,good INTEGER,PRIMARY KEY(ts,url,metric))')
        return c
    def uptime(self,c,url,now):
        out={}
        for days in DAYS:
            metric={}
            for name,total,good in c.execute('SELECT metric,count(*),sum(good) FROM samples WHERE url=? AND ts>=? GROUP BY metric',(url,now-days*86400)):
                metric[name]={'percent':round(100*good/total,2),'samples':total}
            out[str(days)]=metric
        return out
    def snapshot(self):
        with self.lock:return self.state.copy()|{'settings':self.public()}
    def run(self,clients,monitor,snapshots):
        with self.lock:c=dict(self.cfg)
        now=time.time();stamp=int(now)//60*60
        def check(client):
            cfg=client.config;url=cfg['url'];name=cfg['name']
            snap=next((x for x in snapshots if x['url']==url),{})
            health=next((x for x in monitor.get('servers',[]) if x['url']==url),{})
            fresh=now-snap.get('checked_at',0)<90 and 'online' in snap
            row={'name':name,'url':url,'maintenance_until':c['windows'].get(url,0),'checks':{'api':'healthy' if fresh and snap['online'] else 'failed' if fresh else 'unknown'},'targets':{},'hardware':{}}
            configured=dict(c['targets'].get(url,{}))
            # Existing configured listener remains the default for its own family.
            try:
                pair=endpoint(cfg.get('dns_target',''));family=ipaddress.ip_address(pair[0]).version
                if not configured.get('ipv'+str(family)):configured['ipv'+str(family)]=target(cfg['dns_target'],family)
            except (ValueError,TypeError):pass
            for key in ('ipv4','ipv6'):
                value=configured.get(key,'');row['targets'][key]=value;row['checks'][key]='unknown'
                if value:
                    host,port=endpoint(value);res=probe(host,port)
                    row['checks'][key]=res['status'] if res['status'] in ('healthy','failed') else 'unknown'
                    if c['recursion']:row['checks']['recursion_'+key]=recursion(host,port)
            if fresh and snap.get('online'):
                sensors={}
                try:sensors=client.resource('sensors',{})['data']
                except Exception:pass
                row['hardware']=hardware(health.get('system'),sensors)
                # FTL sometimes only exposes disk pressure as a diagnostic message.
                # Never turn a warning into a fabricated percentage.
                try:
                    messages=client.resource('messages',{})['data'].get('messages',[])
                    if isinstance(messages,list):row['disk_warning']=any(isinstance(m,dict) and str(m.get('type','')).upper()=='DISK' for m in messages)
                except Exception:pass
            for key in ('temperature','ram','disk'):
                v=row['hardware'].get(key);limit=c[key]
                row['checks'][key]='failed' if limit and finite(v) and v>=limit else 'healthy' if limit and finite(v) else 'unknown'
            if c['disk'] and 'disk_warning' in row:row['checks']['disk_warning']='failed' if row['disk_warning'] else 'healthy'
            return row
        with ThreadPoolExecutor(max_workers=4) as pool:rows=list(pool.map(check,clients))
        incidents=[]
        with closing(self.db()) as db,db:
            for row in rows:
                url=row['url'];muted=self.muted(url,now)
                for key,state in row['checks'].items():
                    if not muted and key in ('api','ipv4','ipv6','recursion_ipv4','recursion_ipv6') and state in ('healthy','failed'):
                        db.execute('INSERT OR REPLACE INTO samples VALUES(?,?,?,?)',(stamp,url,key,int(state=='healthy')))
                    if key!='api' and not muted:
                        incidents.append(('ops:'+url+':'+key,row['name']+' '+key.replace('_',' '),state,'warning'))
                row['uptime']=self.uptime(db,url,now)
            db.execute('DELETE FROM samples WHERE ts<?',(now-30*86400,))
        heartbeat=None
        if c['heartbeat']:
            try:
                with build_opener(ProxyHandler({}),NoRedirect()).open(Request(c['heartbeat'],method='GET'),timeout=5) as r:heartbeat=200<=r.status<300
            except Exception:heartbeat=False
        with self.lock:self.state={'updated':now,'servers':rows,'heartbeat_ok':heartbeat}
        return incidents
