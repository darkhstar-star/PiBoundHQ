"""Authenticated, opt-in SMTP alerts. No credentials in status or email bodies."""
from email.message import EmailMessage
from email.utils import parseaddr
from pathlib import Path
import json
import os
import re
import smtplib
import ssl
import threading
import time

DEFAULTS={'enabled':False,'host':'','port':587,'security':'starttls','username':'','password':'',
          'sender':'','recipients':[],'failure_checks':2,'recovery_checks':2,'recoveries':True,
          'api_alerts':True,'dns_alerts':True,'blocking_alerts':True}
BAD={'offline','failed','disabled'}
GOOD={'healthy','enabled'}

def save_private(path, payload):
    path.parent.mkdir(parents=True,exist_ok=True)
    tmp=path.with_suffix('.tmp')
    fd=os.open(tmp,os.O_WRONLY|os.O_CREAT|os.O_TRUNC,0o600)
    with os.fdopen(fd,'w') as f:
        os.fchmod(f.fileno(),0o600)
        json.dump(payload,f)
    tmp.replace(path)

def read_json(path, default):
    try:
        return json.loads(path.read_text())
    except FileNotFoundError:
        return default

def address(value):
    # Plain mailbox only; reject header injection and recipient ambiguity.
    if not isinstance(value,str) or len(value)>254 or not re.fullmatch(r'[^\s<>@,;]+@[^\s<>@,;]+',value):
        raise ValueError('Enter plain email addresses (name@example.com).')
    if parseaddr(value)[1]!=value:
        raise ValueError('Enter plain email addresses.')
    return value

def validate(data, old=None):
    if not isinstance(data,dict):
        raise ValueError('Invalid SMTP settings.')
    old=old or DEFAULTS
    c=dict(DEFAULTS)
    for k in ('enabled','recoveries','api_alerts','dns_alerts','blocking_alerts'):
        c[k]=data.get(k,old.get(k,c[k])) is True
    for k in ('host','username','sender'):
        value=data.get(k,old.get(k,''))
        if not isinstance(value,str) or len(value)>254 or any(ord(x)<32 for x in value):
            raise ValueError('Invalid SMTP '+k+'.')
        c[k]=value.strip()
    if c['host'] and (any(x.isspace() or x in '/?#@' for x in c['host']) or c['host'].startswith('-')):
        raise ValueError('Enter an SMTP host without a URL or port.')
    c['security']=data.get('security',old.get('security','starttls'))
    if c['security'] not in ('starttls','tls'):
        raise ValueError('Use STARTTLS or implicit TLS.')
    try:
        c['port']=int(data.get('port',old.get('port',587)))
        for k in ('failure_checks','recovery_checks'):
            c[k]=int(data.get(k,old.get(k,2)))
    except (ValueError,TypeError):
        raise ValueError('Invalid SMTP port or alert delay.')
    if not 1<=c['port']<=65535 or not all(1<=c[k]<=10 for k in ('failure_checks','recovery_checks')):
        raise ValueError('Port must be 1–65535 and checks 1–10.')
    pw=data.get('password')
    if pw is None or pw=='':
        pw=old.get('password','')
    if data.get('clear_password') is True:
        pw=''
    if not isinstance(pw,str) or len(pw)>1024:
        raise ValueError('Invalid SMTP password.')
    c['password']=pw
    recipients=data.get('recipients',old.get('recipients',[]))
    if not isinstance(recipients,list) or len(recipients)>10:
        raise ValueError('Enter up to 10 recipient addresses.')
    c['recipients']=list(dict.fromkeys(address(v.strip()) if isinstance(v,str) else address(v) for v in recipients))
    if c['sender']:
        c['sender']=address(c['sender'])
    if c['enabled'] or c['host']:
        if not c['host'] or not c['sender'] or not c['recipients']:
            raise ValueError('SMTP host, sender and at least one recipient are required.')
        if c['username'] and not c['password']:
            raise ValueError('Enter the SMTP password or app password.')
        if c['password'] and not c['username']:
            raise ValueError('Enter the SMTP username or clear the saved password.')
    return c

def send_email(c, subject, body):
    if not all(c.get(k) for k in ('host','sender','recipients')):
        raise ValueError('Complete SMTP settings first.')
    msg=EmailMessage()
    msg['From']=c['sender']
    # Per-recipient envelope avoids revealing addresses to other recipients.
    msg['To']='undisclosed-recipients:;'
    msg['Subject']=subject
    msg.set_content(body)
    ctx=ssl.create_default_context()
    if c['security']=='tls':
        client=smtplib.SMTP_SSL(c['host'],c['port'],timeout=8,context=ctx)
    else:
        client=smtplib.SMTP(c['host'],c['port'],timeout=8)
    with client as smtp:
        smtp.ehlo()
        if c['security']=='starttls':
            smtp.starttls(context=ctx)
            smtp.ehlo()
        if c['username']:
            smtp.login(c['username'],c['password'])
        refused=smtp.send_message(msg,from_addr=c['sender'],to_addrs=c['recipients'])
        if refused:
            raise smtplib.SMTPRecipientsRefused(refused)

def error_message(exc):
    if isinstance(exc,smtplib.SMTPAuthenticationError):
        return 'SMTP authentication rejected. Verify username and app password.'
    if isinstance(exc,ssl.SSLError):
        return 'TLS verification failed. Check SMTP hostname, TLS mode and certificate.'
    if isinstance(exc,smtplib.SMTPRecipientsRefused):
        return 'One or more recipients were rejected. Check addresses.'
    if isinstance(exc,smtplib.SMTPNotSupportedError):
        return 'SMTP server does not support requested TLS or authentication.'
    return 'SMTP delivery failed. Check hostname, port, firewall, TLS and sender.'

class Mailer:
    def __init__(self,data):
        self.data=Path(data)
        self.lock=threading.RLock()
        self.delivery_lock=threading.Lock()
        self.status={'last_success':None,'last_error':None,'last_attempt':None,'last_auto_attempt':None,'last_auto_success':None,'last_auto_error':None,'last_test_success':None,'last_evaluation':None,'worker_error':None}
        self.checks=[]
        self.last_test=0
        self.retry_after=0
        self.track={}
        self.config_path=self.data/'smtp.json'
        self.state_path=self.data/'smtp-alert-state.json'
        saved=read_json(self.state_path,{})
        if not isinstance(saved,dict):
            saved={}
        if isinstance(saved.get('delivered'),dict):
            self.delivered=saved['delivered']
            self.pending=saved.get('pending',[])
            if not isinstance(self.pending,list):
                self.pending=[]
        else:
            self.delivered=saved
            self.pending=[]
        self.revision=0
    def config(self):
        return DEFAULTS | read_json(self.config_path,{})
    def public(self):
        with self.lock:
            c=self.config()
            return {k:v for k,v in c.items() if k!='password'} | {'has_password':bool(c['password']),
                    'delivery':dict(self.status),'checks':list(self.checks),'pending_count':len(self.pending),'retry_at':self.retry_after or None}
    def persist(self):
        save_private(self.state_path,{'delivered':self.delivered,'pending':self.pending})
    def update(self,data):
        # Serialize writes against sends so a successful disable really disables.
        with self.delivery_lock,self.lock:
            previous=self.config()
            c=validate(data,previous)
            # Reset active incident state when transport or recipient changes, or alerts disabled.
            changed=any(c[k]!=previous.get(k) for k in ('enabled','host','port','security','sender','recipients','username','api_alerts','dns_alerts','blocking_alerts'))
            save_private(self.config_path,c)
            self.revision+=1
            if changed:
                self.delivered={}
                self.track={}
                self.pending=[]
                self.checks=[]
                self.persist()
            self.retry_after=0
            return self.public()
    def test(self):
        with self.delivery_lock:
            with self.lock:
                now=time.time()
                if now-self.last_test<15:
                    raise ValueError('Wait 15 seconds before another test.')
                self.last_test=now
                c=self.config()
                if not c['host']:
                    raise ValueError('Save SMTP settings before sending a test.')
            return self._send(c,'PiBoundHQ · SMTP test','Your PiBoundHQ SMTP configuration is working. This is a test email, not a health incident.',automatic=False)
    def _send(self,c,subject,body,automatic=True):
        with self.lock:
            self.status['last_attempt']=time.time()
            if automatic:self.status['last_auto_attempt']=self.status['last_attempt']
        try:
            send_email(c,subject,body)
        except Exception as exc:
            with self.lock:
                self.status['last_error']=error_message(exc)
                if automatic:self.status['last_auto_error']=self.status['last_error']
            return False
        with self.lock:
            self.status['last_error']=None
            if automatic:self.status['last_auto_error']=None
            self.status['last_success']=time.time()
            self.status['last_auto_success' if automatic else 'last_test_success']=self.status['last_success']
        return True
    def worker_error(self):
        with self.lock:
            self.status['worker_error']='Automatic alert check interrupted. Retrying.'
    def evaluate(self,statuses,now=None):
        """Track confirmed transitions, persist unsent events, retry after failures."""
        now=time.time() if now is None else now
        with self.delivery_lock:
            with self.lock:
                c=self.config()
                self.status['last_evaluation']=now
                self.status['worker_error']=None
                if not c['enabled']:
                    self.track={}
                    self.checks=[]
                    return
                unique={k:(s,l) for k,s,l in statuses}
                active={k for k in unique if c['dns_alerts'] and k.startswith('dns|')}
                active.update(k for k in unique if k.endswith('|api') and c['api_alerts'])
                active.update(k for k in unique if k.endswith('|blocking') and c['blocking_alerts'])
                self.track={k:v for k,v in self.track.items() if k in active and unique[k][0] in BAD|GOOD}
                checks=[]
                changed=False
                planned=dict(self.delivered)
                for item in self.pending:
                    planned[item['key']]=item['state']
                for key in sorted(active):
                    state,label=unique[key]
                    if state not in BAD|GOOD:
                        checks.append({'label':label,'state':state,'count':0,'required':c['failure_checks'],'notification':'not evaluated'})
                        continue
                    old=self.track.get(key)
                    n=old[1]+1 if old and old[0]==state else 1
                    self.track[key]=(state,n)
                    sent=planned.get(key)
                    required=c['failure_checks'] if state in BAD else c['recovery_checks']
                    if state in BAD and n>=required and sent!=state:
                        self.pending.append({'key':key,'state':state,'label':label,'recovery':False,'at':now})
                        planned[key]=state
                        changed=True
                    elif state in GOOD and n>=required and sent in BAD:
                        self.pending.append({'key':key,'state':state,'label':label,'recovery':True,'at':now})
                        planned[key]=state
                        changed=True
                    queued=any(item['key']==key for item in self.pending)
                    note='queued' if queued else 'alerted' if state in BAD and self.delivered.get(key)==state else 'waiting for confirmation' if state in BAD else 'normal'
                    checks.append({'label':label,'state':state,'count':min(n,required),'required':required,'notification':note})
                self.checks=checks
                if changed:
                    # Preserve unsent transitions across app restarts, bounded to 200 events.
                    if len(self.pending)>200:
                        self.pending=self.pending[-200:]
                    self.persist()
                if not self.pending or now<self.retry_after:
                    return
                batch=list(self.pending)
                outgoing=[item for item in batch if not item['recovery'] or c['recoveries']]
                lines=['PiBoundHQ detected the following confirmed health changes:','']
                for item in outgoing:
                    stamp=time.strftime('%Y-%m-%d %H:%M:%S UTC',time.gmtime(item['at']))
                    lines.append(('RECOVERED' if item['recovery'] else 'PROBLEM')+' | '+item['label']+' | '+item['state']+' | '+stamp)
                lines+=['','Checks are performed from the PiBoundHQ container; API availability is not DNS availability.','Open the PiBoundHQ dashboard for details.']
            if outgoing:
                problems=sum(not item['recovery'] for item in outgoing)
                subject=f'PiBoundHQ · {problems} problem(s), {len(outgoing)-problems} recovery event(s)'
                if not self._send(c,subject,'\n'.join(lines)):
                    with self.lock:
                        self.retry_after=now+120
                    return
            with self.lock:
                for item in batch:
                    self.delivered[item['key']]=item['state']
                self.pending=[]
                self.persist()
                self.retry_after=0
                for check in self.checks:
                    if check['notification']=='queued':
                        check['notification']='alerted' if check['state'] in BAD else 'recovered'
