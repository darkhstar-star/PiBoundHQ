"""Opt-in, allowlisted Pi-hole actions with durable audit and sequential safety."""
import json, os, threading, time, uuid
from pathlib import Path
from urllib.error import HTTPError
from monitoring import endpoint, probe

ACTIONS={'gravity':('action/gravity',None),'restart':('action/restartdns',None),'pause':('dns/blocking',None),'enable':('dns/blocking',{'blocking':True}),'flush_logs':('action/flush/logs',None)}
DISRUPTIVE={'gravity','restart'}
def enabled():return os.environ.get('TWINHOLE_ENABLE_MAINTENANCE')=='1'
def logs_enabled():return enabled() and os.environ.get('TWINHOLE_ENABLE_LOG_FLUSH')=='1'
def validate(payload,n):
    if not isinstance(payload,dict):raise ValueError('Invalid request.')
    action=payload.get('action');targets=payload.get('targets');seconds=payload.get('seconds',60)
    if action not in ACTIONS or not isinstance(targets,list) or not targets or len(targets)>n or any(type(i) is not int or i<0 or i>=n for i in targets) or len(set(targets))!=len(targets):raise ValueError('Select valid Pi-hole targets and an action.')
    if payload.get('confirm')!=action.upper():raise ValueError('Confirm the selected action.')
    if action=='pause' and (type(seconds) is not int or seconds not in (30,60,300,600)):raise ValueError('Choose a timed pause (30 seconds to 10 minutes).')
    if action=='flush_logs' and (not logs_enabled() or len(targets)!=1):raise ValueError('Log deletion requires separate opt-in and one server.')
    if n==1 and action in DISRUPTIVE and payload.get('single_outage') is not True:raise ValueError('Acknowledge temporary DNS downtime for a single server.')
    return action,targets,seconds

def dns_ok(client):
    try:
        pair=endpoint(client.config.get('dns_target',''))
        return probe(*pair).get('status')=='healthy'
    except Exception:return False

def api_ok(client):
    try:return isinstance(client.get('stats/summary').get('queries'),dict)
    except Exception:return False

def wait_ready(client,attempts=12,delay=5):
    consecutive=0
    for i in range(attempts):
        if delay:time.sleep(delay)
        consecutive=consecutive+1 if api_ok(client) and dns_ok(client) else 0
        if consecutive>=2:return True
    return False

class Maintenance:
    def __init__(self,data):
        self.data=Path(data);self.lock=threading.RLock();self.path=self.data/'maintenance.json';self.rows=[]
        if self.path.exists():
            self.rows=json.loads(self.path.read_text())
            changed=False
            for row in self.rows:
                if row.get('status') in ('queued','running'):
                    row.update(status='interrupted',message='PiBoundHQ restarted. Check the Pi-hole before retrying.');changed=True
            if changed:self.save()
    def save(self):
        self.data.mkdir(parents=True,exist_ok=True)
        tmp=self.path.with_suffix('.tmp')
        fd=os.open(tmp,os.O_WRONLY|os.O_CREAT|os.O_TRUNC,0o600)
        with os.fdopen(fd,'w') as f:json.dump(self.rows[-200:],f)
        tmp.replace(self.path)
    def snapshot(self):
        with self.lock:
            return {'enabled':enabled(),'logs_enabled':logs_enabled(),'busy':any(r['status'] in ('queued','running') for r in self.rows),'jobs':json.loads(json.dumps(self.rows[-50:][::-1]))}
    def start(self,payload,clients,operation_lock,on_finish=lambda:None):
        if not enabled():raise ValueError('Maintenance is disabled in deployment settings.')
        action,targets,seconds=validate(payload,len(clients))
        # Bind target selection to current URLs and reject stale UI choices.
        if payload.get('urls')!=[clients[i].config['url'] for i in targets]:raise ValueError('Connections changed. Refresh and reselect targets.')
        if not operation_lock.acquire(blocking=False):raise ValueError('Another maintenance or configuration operation is running.')
        try:
            row={'id':uuid.uuid4().hex,'ts':time.time(),'action':action,'status':'queued','targets':[clients[i].config['name'] for i in targets],'steps':[],'message':'Waiting for checks'}
            with self.lock:
                self.rows=(self.rows+[row])[-200:];self.save()
            threading.Thread(target=self.run,args=(row,action,targets,seconds,clients,operation_lock,on_finish),daemon=True).start()
            return {'id':row['id']}
        except Exception:
            operation_lock.release();raise
    def update(self,row,**changes):
        with self.lock:row.update(changes);self.save()
    def step(self,row,client,status,message):
        with self.lock:
            row['steps'].append({'name':client.config['name'],'ts':time.time(),'status':status,'message':message});self.save()
    def run(self,row,action,targets,seconds,clients,operation_lock,on_finish):
        try:
            self.update(row,status='running',message='Executing selected targets one at a time.')
            for index in targets:
                c=clients[index]
                if not enabled() or (action=='flush_logs' and not logs_enabled()):
                    self.step(row,c,'skipped','Maintenance permission disabled.');break
                if not api_ok(c):
                    self.step(row,c,'failed','Pi-hole API unavailable. No action sent.');break
                if action in DISRUPTIVE:
                    if not dns_ok(c):
                        self.step(row,c,'failed','Target DNS listener must be configured and healthy. No action sent.');break
                    if len(clients)>1 and not any(dns_ok(other) and endpoint(other.config['dns_target'])!=endpoint(c.config['dns_target']) for j,other in enumerate(clients) if j!=index):
                        self.step(row,c,'failed','No other configured DNS listener is confirmed healthy. No action sent.');break
                path,payload=ACTIONS[action]
                if action=='pause':
                    try:
                        if c.get('dns/blocking').get('blocking')!='enabled':raise ValueError()
                    except Exception:
                        self.step(row,c,'failed','Blocking must be confirmed enabled before a timed pause. No action sent.');break
                    payload={'blocking':False,'timer':seconds}
                self.step(row,c,'running','Sending allowlisted API request.')
                try:
                    c.maintenance_request(path,payload)
                except HTTPError as e:
                    code=e.code;e.close()
                    self.step(row,c,'failed',f'Pi-hole rejected the request (HTTP {code}). Check API permissions and endpoint availability.');break
                except Exception:
                    self.step(row,c,'uncertain','Request did not return a confirmed response. It may have executed; check Pi-hole manually.');break
                if action in DISRUPTIVE and not wait_ready(c):
                    self.step(row,c,'failed','API or direct DNS check did not recover. Stopped before remaining servers.');break
                if action in ('pause','enable'):
                    try:
                        expected='disabled' if action=='pause' else 'enabled'
                        result=c.get('dns/blocking')
                        if result.get('blocking')!=expected:raise ValueError()
                        if action=='pause' and (not isinstance(result.get('timer'),(int,float)) or not 0<result['timer']<=seconds):
                            # Never intentionally leave an unverified permanent disable after a timed-pause request.
                            c.maintenance_request('dns/blocking',{'blocking':True});raise ValueError()
                    except Exception:
                        self.step(row,c,'uncertain','Blocking state or pause timer could not be verified. If an invalid timer was returned, PiBoundHQ attempted to re-enable blocking. Check Pi-hole before retrying.');break
                self.step(row,c,'completed','API acknowledged; '+('API and DNS responsive.' if action in DISRUPTIVE else 'requested action accepted.'))
            else:
                self.update(row,status='completed',message='All selected targets completed.');return
            self.update(row,status='stopped',message='Stopped before remaining targets. Review the audit steps; no automatic retry.')
        except Exception:
            try:self.update(row,status='stopped',message='Maintenance interrupted or audit storage unavailable. Check Pi-hole manually.')
            except Exception:pass
        finally:
            operation_lock.release()
            try:on_finish()
            except Exception:pass
