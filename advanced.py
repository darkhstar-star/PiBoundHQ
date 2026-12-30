"""Opt-in infrastructure monitoring, durable incidents and local backups."""
import os, math, time, json, sqlite3, threading, secrets, hmac, hashlib, re
from pathlib import Path
from contextlib import closing
from urllib.parse import urlsplit
from urllib.request import Request, build_opener, HTTPRedirectHandler, ProxyHandler
from concurrent.futures import ThreadPoolExecutor
from monitoring import endpoint, LAN
from dnschecks import dnssec, benchmark
import ipaddress

METRICS=('total.num.queries','total.num.cachehits','total.num.cachemiss','total.num.recursivereplies','total.num.expired','total.recursion.time.avg','total.recursion.time.median','num.answer.rcode.SERVFAIL','num.answer.bogus','num.answer.secure','num.query.tcp','num.query.tcpout','mem.cache.rrset','mem.cache.message','time.up')
CONFIG_RESOURCES=('lists','domains','groups','clients','local_dns','local_cname','configured_upstreams')
DEFAULT={'enabled':False,'dnssec':True,'benchmark':True,'list_age_hours':48,'latency_ms':150,'change_percent':30,'backup_hours':24,'webhook':'','webhook_kind':'json','quiet_start':'','quiet_end':'','maintenance_until':0,'advanced_email':False,'agents':[]}

def finite(v):return isinstance(v,(float,int)) and not isinstance(v,bool) and math.isfinite(v)
def save_json(path,value):
    path.parent.mkdir(parents=True,exist_ok=True)
    tmp=path.with_name(path.name+'.'+secrets.token_hex(4))
    with os.fdopen(os.open(tmp,os.O_WRONLY|os.O_CREAT|os.O_EXCL,0o600),'w') as f:json.dump(value,f,allow_nan=False)
    tmp.replace(path)
def read_json(path,default):
    try:return json.loads(path.read_text())
    except FileNotFoundError:return default
def safe_endpoint(value):
    host,port=endpoint(value);ip=ipaddress.ip_address(host)
    if not any(ip in n for n in LAN) and not ip.is_loopback:raise ValueError('Use private resolver addresses.')
    return host,port
def key_for(pair):return ('['+pair[0]+']' if ':' in pair[0] else pair[0])+'#'+str(pair[1])
def token_hash(token):return hashlib.sha256(token.encode()).hexdigest()
def pct(a,b):return round(a/b*100,2) if finite(a) and finite(b) and b>0 else None
def newer_version(local,remote):
    # Only numeric stable release strings are comparable, not branches or prereleases.
    def parse(v):
        if not isinstance(v,str) or not re.fullmatch(r'v?\d+(?:\.\d+){1,3}',v):return None
        parts=tuple(int(x) for x in v.lstrip('v').split('.'))
        return parts+(0,)*(4-len(parts))
    a,b=parse(local),parse(remote)
    return b>a if a is not None and b is not None else None
def delta(a,b):return a-b if finite(a) and finite(b) and a>=b else None
def age_hours(ts,now):return round(max(0,now-ts)/3600,1) if finite(ts) and ts>0 and ts<=now+300 else None
def normalize_report(raw):
    stats=raw.get('stats',{})
    if not isinstance(stats,dict):raise ValueError('Invalid metrics.')
    stats={k:v for k,v in stats.items() if k in METRICS and finite(v) and v>=0}
    paths=[]
    if not isinstance(raw.get('paths',[]),list):raise ValueError('Invalid paths.')
    for row in raw.get('paths',[])[:20]:
        if not isinstance(row,dict):continue
        target=key_for(safe_endpoint(row.get('target','')))
        status=row.get('status')
        if status not in ('healthy','failed','unknown'):continue
        ms=row.get('ms')
        paths.append({'target':target,'status':status,'ms':ms if finite(ms) and ms>=0 else None})
    version=raw.get('version')
    native=raw.get('unbound_status')
    if native not in ('ok','disabled','missing-client','permission-denied','unreachable','timeout','invalid-output','control-failed'):native='ok' if stats else 'unknown'
    if native=='ok' and not stats:native='invalid-output'
    return {'stats':stats,'paths':paths,'version':version[:100] if isinstance(version,str) else None,'unbound_status':native}

def classify(paths,expected,direct):
    """Only assert full health if every expected host->resolver path was tested."""
    if not expected:return 'unknown'
    if any(v=='failed' for v in direct) and all(v=='failed' for v in direct):return 'critical'
    by_path={(p['source'],p['target']):p['status'] for p in paths}
    statuses=[by_path.get(e,'unknown') for e in expected]
    if all(v=='healthy' for v in statuses) and direct and all(v=='healthy' for v in direct):return 'healthy'
    if 'failed' in statuses or 'failed' in direct:
        if 'healthy' in statuses or 'healthy' in direct:return 'degraded'
        return 'critical' if all(v=='failed' for v in statuses) else 'unknown'
    return 'unknown'

class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self,*args,**kwargs):return None

class Advanced:
    def __init__(self,data):
        self.data=Path(data);self.lock=threading.RLock();self.run_lock=threading.Lock()
        self.cfg_path=self.data/'advanced.json'
        self.state={'updated':None,'redundancy':'unknown','agents':[],'resolvers':[],'lists':[],'versions':[],'checks':[],'expected':[]}
        self.config=DEFAULT|read_json(self.cfg_path,{})
        self.reports=read_json(self.data/'agent-reports.json',{})
        self.last_test=0
        self.delivery_lock=threading.Lock()
    def public(self):
        with self.lock:
            c={k:v for k,v in self.config.items() if k not in ('webhook','agents')}
            c['has_webhook']=bool(self.config['webhook'])
            c['agents']=[{k:v for k,v in a.items() if k!='hash'} for a in self.config['agents']]
            return c
    def update(self,p):
        with self.lock:
            c=dict(self.config)
            for k in ('enabled','dnssec','benchmark','advanced_email'):
                if k in p:c[k]=p[k] is True
            for k,lo,hi in [('list_age_hours',1,720),('latency_ms',10,5000),('change_percent',5,100),('backup_hours',0,168)]:
                if k in p:
                    v=int(p[k])
                    if not lo<=v<=hi:raise ValueError('Threshold outside supported range.')
                    c[k]=v
            for k in ('quiet_start','quiet_end'):
                if k in p:
                    v=str(p[k])
                    if v and not re.fullmatch(r'(?:[01]\d|2[0-3]):[0-5]\d',v):raise ValueError('Use HH:MM.')
                    c[k]=v
            if 'maintenance_minutes' in p:
                mins=int(p['maintenance_minutes'])
                if not 0<=mins<=1440:raise ValueError('Maintenance must be 0–1440 minutes.')
                c['maintenance_until']=time.time()+mins*60 if mins else 0
            if p.get('clear_webhook'):c['webhook']=''
            elif p.get('webhook'):
                u=urlsplit(p['webhook'])
                if u.scheme!='https' or not u.hostname or u.username or u.password or u.fragment or len(p['webhook'])>2048:raise ValueError('Use a HTTPS webhook without URL credentials.')
                c['webhook']=p['webhook']
            if 'webhook_kind' in p:
                if p['webhook_kind'] not in ('json','ntfy','discord'):raise ValueError('Invalid webhook format.')
                c['webhook_kind']=p['webhook_kind']
            save_json(self.cfg_path,c);self.config=c
            return self.public()
    def agent_action(self,p):
        with self.lock:
            c=dict(self.config);agents=list(c['agents'])
            ident=str(p.get('id',''))
            if not re.fullmatch('[a-zA-Z0-9_-]{1,40}',ident):raise ValueError('Agent ID: letters, numbers, underscores, hyphens.')
            agents=[a for a in agents if a['id']!=ident]
            result={}
            if not p.get('remove'):
                if len(agents)>=12:raise ValueError('Maximum 12 agents.')
                source=p.get('source')
                if source is not None and (type(source) is not int or not 0<=source<4):raise ValueError('Choose a Pi-hole source or monitoring only.')
                if source is not None and any(a['source']==source for a in agents):raise ValueError('Only one path agent per Pi-hole source; use stats-only for other agents.')
                token=secrets.token_urlsafe(32)
                agents.append({'id':ident,'source':source,'hash':token_hash(token)})
                result={'token':token,'id':ident}
            c['agents']=agents
            save_json(self.cfg_path,c);self.config=c
            self.reports.pop(ident,None);save_json(self.data/'agent-reports.json',self.reports)
            return result|{'settings':self.public()}
    def remap_sources(self,old_urls,new_urls):
        with self.lock:
            c=dict(self.config);agents=[]
            for a in c['agents']:
                a=dict(a);i=a.get('source')
                if i is not None:
                    url=old_urls[i] if 0<=i<len(old_urls) else None
                    a['source']=new_urls.index(url) if url in new_urls else None
                agents.append(a)
            c['agents']=agents
            save_json(self.cfg_path,c);self.config=c
    def ingest(self,ident,token,raw):
        with self.lock:
            agent=next((a for a in self.config['agents'] if a['id']==ident),None)
            if not agent or not hmac.compare_digest(agent['hash'],token_hash(token)):return False
            report=normalize_report(raw)
            old=self.reports.get(ident,{})
            if time.time()-old.get('received',0)<5:return True
            self.reports[ident]=report|{'received':time.time()}
            save_json(self.data/'agent-reports.json',self.reports)
            return True
    def db(self):
        self.data.mkdir(parents=True,exist_ok=True)
        c=sqlite3.connect(self.data/'advanced.sqlite3',timeout=10)
        c.execute('CREATE TABLE IF NOT EXISTS samples(ts INTEGER, key TEXT, data TEXT, PRIMARY KEY(ts,key))')
        c.execute('CREATE TABLE IF NOT EXISTS incidents(id INTEGER PRIMARY KEY, key TEXT, label TEXT, severity TEXT, opened REAL, closed REAL, acknowledged INTEGER DEFAULT 0)')
        c.execute('CREATE TABLE IF NOT EXISTS outbox(id INTEGER PRIMARY KEY, text TEXT, sent INTEGER DEFAULT 0, email_sent INTEGER DEFAULT 0)')
        if 'email_sent' not in [r[1] for r in c.execute('PRAGMA table_info(outbox)')]:c.execute('ALTER TABLE outbox ADD COLUMN email_sent INTEGER DEFAULT 0')
        c.execute('CREATE TABLE IF NOT EXISTS list_baselines(key TEXT PRIMARY KEY, ts INTEGER, count REAL)')
        return c
    def sample(self,c,key,data,now):
        c.execute('INSERT OR REPLACE INTO samples VALUES(?,?,?)',(int(now)//60*60,key,json.dumps(data,allow_nan=False)))
    def previous(self,c,key,now):
        r=c.execute('SELECT ts,data FROM samples WHERE key=? AND ts<? ORDER BY ts DESC LIMIT 1',(key,int(now)//60*60)).fetchone()
        return (r[0],json.loads(r[1])) if r else (None,{})
    def incidents(self):
        with closing(self.db()) as c:
            return [dict(zip(('id','key','label','severity','opened','closed','acknowledged'),r)) for r in c.execute('SELECT * FROM incidents ORDER BY opened DESC LIMIT 150')]
    def acknowledge(self,ident):
        with closing(self.db()) as c,c:c.execute('UPDATE incidents SET acknowledged=1 WHERE id=?',(int(ident),))
    def reconcile(self,c,checks,now):
        active={r[1]:r for r in c.execute('SELECT * FROM incidents WHERE closed IS NULL')}
        for key,label,status,severity in checks:
            old=active.get(key)
            if status=='failed' and not old:
                c.execute('INSERT INTO incidents(key,label,severity,opened) VALUES(?,?,?,?)',(key,label,severity,now))
                c.execute('INSERT INTO outbox(text) VALUES(?)',('PROBLEM '+severity.upper()+': '+label,))
            elif status=='healthy' and old:
                c.execute('UPDATE incidents SET closed=? WHERE id=?',(now,old[0]))
                c.execute('INSERT INTO outbox(text) VALUES(?)',('RECOVERED: '+label,))
        c.execute('DELETE FROM incidents WHERE closed IS NOT NULL AND closed<?',(now-90*86400,))
        c.execute('DELETE FROM samples WHERE ts<?',(now-90*86400,))
        c.execute('DELETE FROM list_baselines WHERE ts<?',(now-90*86400,))
        c.execute('DELETE FROM outbox WHERE id NOT IN (SELECT id FROM outbox ORDER BY id DESC LIMIT 200)')
    def deliver(self,test=False):
        with self.delivery_lock:
            if test:
                if time.time()-self.last_test<15:raise ValueError('Wait 15 seconds before another test.')
                self.last_test=time.time()
            return self._deliver(test)
    def _deliver(self,test=False):
        with self.lock:c=dict(self.config)
        if not c['webhook'] and (test or not c['advanced_email']):return False
        if not test:
            stamp=time.strftime('%H:%M',time.localtime())
            start,end=c['quiet_start'],c['quiet_end']
            if c['maintenance_until']>time.time() or (start and end and start!=end and (start<=stamp<end if start<end else stamp>=start or stamp<end)):return False
        with closing(self.db()) as db,db:
            if not test and c['advanced_email']:
                from notifications import read_json as read_smtp, validate, send_email
                try:
                    smtp=validate(read_smtp(self.data/'smtp.json',{}))
                    pending=db.execute('SELECT id,text FROM outbox WHERE email_sent=0 ORDER BY id LIMIT 20').fetchall()
                    if smtp['enabled'] and pending:
                        messages=[r[1] for r in pending if smtp['recoveries'] or not r[1].startswith('RECOVERED')]
                        if messages:send_email(smtp,'PiBoundHQ infrastructure incidents','\n'.join(messages))
                        db.executemany('UPDATE outbox SET email_sent=1 WHERE id=?',[(r[0],) for r in pending])
                except Exception:pass
            if not c['webhook']:return False
            rows=db.execute('SELECT id,text FROM outbox WHERE sent=0 ORDER BY id LIMIT 20').fetchall() if not test else []
            if not rows and not test:return True
            msg='PiBoundHQ test notification' if test else '\n'.join(r[1] for r in rows)
            # Discord limit; one batch is marked delivered only if full message fits.
            if len(msg)>1800 and not test:
                rows=rows[:1];msg=rows[0][1]
            kind=c['webhook_kind']
            payload=msg.encode() if kind=='ntfy' else json.dumps({'content':msg} if kind=='discord' else {'source':'PiBoundHQ','message':msg}).encode()
            try:
                req=Request(c['webhook'],data=payload,headers={'Content-Type':'text/plain; charset=utf-8' if kind=='ntfy' else 'application/json'},method='POST')
                with build_opener(ProxyHandler({}),NoRedirect()).open(req,timeout=8) as r:
                    if not 200<=r.status<300:return False
            except Exception:return False
            if rows:db.executemany('UPDATE outbox SET sent=1 WHERE id=?',[(r[0],) for r in rows])
            return True
    def backup(self,clients):
        data={'created':time.time(),'servers':[]}
        for client in clients:
            entry={'name':client.config['name'],'url':client.config['url'],'resources':{},'errors':[]}
            for resource in CONFIG_RESOURCES:
                try:entry['resources'][resource]=client.resource(resource,{})['data']
                except Exception:entry['errors'].append(resource)
            data['servers'].append(entry)
        if not data['servers']:raise ValueError('Connect Pi-holes first.')
        path=self.data/'backups'/('config-'+str(int(time.time()))+'.json')
        save_json(path,data)
        for old in sorted(path.parent.glob('config-*.json'),reverse=True)[14:]:old.unlink()
        return {'filename':path.name,'complete':all(not s['errors'] for s in data['servers'])}
    def backups(self):
        return [{'filename':p.name,'size':p.stat().st_size,'created':p.stat().st_mtime} for p in sorted((self.data/'backups').glob('config-*.json'),reverse=True)[:15]]
    def history(self,days):
        if days not in (1,7,30,90):raise ValueError('Invalid range')
        with closing(self.db()) as c:
            rows=c.execute('SELECT ts,key,data FROM samples WHERE ts>=? ORDER BY ts DESC LIMIT 20000',(time.time()-days*86400,)).fetchall()
        return [{'ts':r[0],'key':r[1],'data':json.loads(r[2])} for r in reversed(rows)]
    def snapshot(self):
        with self.lock:return self.state.copy()|{'settings':self.public(),'incidents':self.incidents(),'backups':self.backups()}
    def run(self,clients,monitor,snapshots):
        if not self.run_lock.acquire(False):return
        try:self._run(clients,monitor,snapshots)
        finally:self.run_lock.release()
    def _run(self,clients,monitor,snapshots):
        now=time.time()
        windows=read_json(self.data/'operations.json',{}).get('windows',{})
        with self.lock:c=dict(self.config);reports=dict(self.reports)
        if not c['enabled']:
            with self.lock:self.state={'updated':None,'redundancy':'unknown','agents':[],'resolvers':[],'lists':[],'versions':[],'checks':[],'expected':[]}
            return
        expected=[];targets=set();paths=[];direct=[];agent_rows=[];checks=[];resolvers=[];lists=[];versions=[];performance=[]
        for i,client in enumerate(clients):
            cfg=client.config
            server=next((s for s in monitor.get('servers',[]) if s['url']==cfg['url']),{})
            pairs=set()
            for v in cfg.get('expected_upstreams',[]):
                try:pairs.add(safe_endpoint(v))
                except ValueError:pass
            for r in server.get('rows',[]):
                if r.get('configured') is True:
                    try:pairs.add(safe_endpoint(key_for((r['host'],r['port']))))
                    except ValueError:pass
            for pair in pairs:
                expected.append((i,key_for(pair)))
                if not ipaddress.ip_address(pair[0]).is_loopback:targets.add(pair)
            health=server.get('direct_dns',{}).get('health',{})
            direct.append(health.get('status','unknown') if now-health.get('checked_at',0)<120 else 'unknown')
        with closing(self.db()) as db,db:
            for a in c['agents']:
                r=reports.get(a['id'],{});fresh=now-r.get('received',0)<150
                st=r.get('stats',{}) if fresh else {}
                row={'id':a['id'],'source':a['source'],'fresh':fresh,'received':r.get('received'),'stats':st,'unbound_status':r.get('unbound_status','ok' if st else 'unknown') if fresh else 'unknown','version':r.get('version') if fresh else None,'paths':r.get('paths',[]) if fresh else []}
                if fresh:
                    ts,prev=self.previous(db,'agent:'+a['id'],now)
                    dq=delta(st.get('total.num.queries'),prev.get('total.num.queries'))
                    dh=delta(st.get('total.num.cachehits'),prev.get('total.num.cachehits'))
                    row['qps']=round(dq/(now-ts),2) if dq is not None and ts and now>ts else None
                    row['cache_hit_percent']=pct(dh,dq)
                    row['lifetime_cache_hit_percent']=pct(st.get('total.num.cachehits'),st.get('total.num.queries'))
                    self.sample(db,'agent:'+a['id'],st,now)
                if a['source'] is not None:
                    paths.extend(dict(p,source=a['source'],agent=a['id']) for p in row['paths'])
                agent_rows.append(row)
                checks.append(('agent:'+a['id'],'Agent '+a['id'],'healthy' if fresh else 'failed','warning'))
            # Dashboard-origin probes cannot establish Pi-hole-host connectivity.
            def test(pair):
                h,p=pair
                return {'target':key_for(pair),'dnssec':dnssec(h,p) if c['dnssec'] else {'status':'unknown','reason':'Disabled'},'benchmark':benchmark(h,p) if c['benchmark'] else {}}
            with ThreadPoolExecutor(max_workers=8) as pool:resolvers=list(pool.map(test,sorted(targets)[:16]))
            for r in resolvers:
                target=r['target'];b=r['benchmark'];d=r['dnssec']
                checks.append(('dnssec:'+target,'DNSSEC validation '+target,d['status'],'critical'))
                if b.get('samples',0):
                    checks.append(('latency:'+target,'DNS response latency '+target,'failed' if b['p95']>c['latency_ms'] else 'healthy','warning'))
                self.sample(db,'resolver:'+target,b|{'dnssec':d['status']},now)
            for client in clients:
                name=client.config['name'];url=client.config['url']
                try:
                    raw=client.resource('lists',{})['data']['lists']
                    if not isinstance(raw,list):raise ValueError()
                    for r in raw[:2000]:
                        address=str(r.get('address',''))[:1024];kind=str(r.get('type',''))
                        key='list:'+hashlib.sha256((url+'|'+kind+'|'+address).encode()).hexdigest()[:24]
                        age=age_hours(r.get('date_updated'),now);n=r.get('number');enabled=r.get('enabled') in (True,1)
                        baseline=db.execute('SELECT count FROM list_baselines WHERE key=?',(key,)).fetchone()
                        old=baseline[0] if baseline else None;change=(n-old)/old*100 if finite(n) and finite(old) and old>0 else None
                        entry={'server':name,'address':address,'type':kind,'enabled':enabled,'age_hours':age,'count':n,'status_code':r.get('status'),'invalid':r.get('invalid_domains'),'change_percent':round(change,1) if change is not None else None}
                        lists.append(entry)
                        if enabled and windows.get(url,0)<=now:
                            code=r.get('status')
                            checks.append((key+':download',name+' list download ('+key[-8:]+')','failed' if code in (3,4) else 'healthy' if code in (1,2) else 'unknown','critical' if code==4 else 'warning'))
                            checks.append((key+':age',name+' list freshness ('+key[-8:]+')','unknown' if age is None else 'failed' if age>c['list_age_hours'] else 'healthy','warning'))
                            if change is not None and abs(change)>=c['change_percent']:
                                checks.append((key+':change',name+' list domain count changed substantially','failed','warning'))
                            elif change is not None:checks.append((key+':change',name+' list domain count changed substantially','healthy','warning'))
                        db.execute('INSERT OR REPLACE INTO list_baselines VALUES(?,?,?)',(key,int(now),n if finite(n) else None))
                except Exception:lists.append({'server':name,'error':'List data unavailable'})
                try:
                    v=client.resource('version',{})['data'].get('version',{})
                    for k in ('core','web','ftl'):
                        local=v.get(k,{}).get('local',{}).get('version')
                        remote=v.get(k,{}).get('remote',{}).get('version')
                        available=newer_version(local,remote)
                        versions.append({'server':name,'component':k,'installed':local,'reported_remote':remote,'different':bool(local and remote and local!=remote),'update_available':available})
                        if available is not None:checks.append(('update:'+url+':'+k,name+' '+k+' newer release reported','failed' if available else 'healthy','info'))
                except Exception:pass
                snap=next((s for s in snapshots if s['url']==url and s.get('online')),None)
                if snap:
                    q=snap.get('summary',{}).get('queries',{});freq=q.get('frequency')
                    stats={'frequency':freq,'total':q.get('total'),'blocked':q.get('blocked'),'cached':q.get('cached')}
                    ts,prev=self.previous(db,'pihole:'+name,now);old=prev.get('frequency')
                    if finite(freq) and finite(old) and old>=1:
                        checks.append(('traffic:'+url,name+' unusual query rate','failed' if freq>old*3 and freq-old>5 else 'healthy','warning'))
                    self.sample(db,'pihole:'+name,stats,now)
                    gravity=snap.get('summary',{}).get('gravity',{});updated=gravity.get('last_update')
                    if isinstance(updated,dict):updated=updated.get('absolute')
                    gage=age_hours(updated,now)
                    performance.append({'server':name,'frequency':freq,'total':q.get('total'),'gravity_age_hours':gage,'gravity_domains':gravity.get('domains_being_blocked')})
                    checks.append(('gravity:'+url,name+' gravity database age','unknown' if gage is None else 'failed' if gage>c['list_age_hours'] else 'healthy','warning'))
            overall=classify(paths,expected,direct)
            checks.append(('redundancy','DNS redundancy','failed' if overall in ('degraded','critical') else 'healthy' if overall=='healthy' else 'unknown','critical' if overall=='critical' else 'warning'))
            for p in paths:
                checks.append(('path:'+str(p['source'])+':'+p['target'],'Pi-hole '+str(p['source']+1)+' → '+p['target'],p['status'],'warning'))
            muted={client.config['url'] for client in clients if windows.get(client.config['url'],0)>now}
            muted_indices={i for i,client in enumerate(clients) if client.config['url'] in muted}
            muted_agents={a['id'] for a in c['agents'] if a.get('source') in muted_indices}
            def keep(check):
                k=check[0]
                if any(k.startswith(('update:'+u+':','traffic:'+u,'gravity:'+u)) for u in muted):return False
                if k.startswith('path:') and k.split(':',2)[1] in {str(i) for i in muted_indices}:return False
                if k.startswith('agent:') and k[6:] in muted_agents:return False
                return True
            self.reconcile(db,[check for check in checks if keep(check)],now)
        if c['backup_hours'] and clients:
            backups=self.backups()
            if not backups or now-backups[0]['created']>=c['backup_hours']*3600:
                try:self.backup(clients)
                except Exception:pass
        delivery=self.deliver()
        with self.lock:self.state={'updated':now,'redundancy':overall,'agents':agent_rows,'resolvers':resolvers,'lists':lists,'versions':versions,'checks':[{'key':k,'label':l,'status':s,'severity':v} for k,l,s,v in checks],'expected':[{'source':i,'target':t} for i,t in expected],'paths':paths,'direct':direct,'performance':performance,'webhook_ok':delivery}
