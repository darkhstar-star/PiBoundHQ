"""Local account/session management and RFC 6238 TOTP. Legacy Basic clients remain supported unless OTP is enabled."""
import base64
import hashlib
import hmac
import json
import re
import secrets
import struct
import threading
import time
from pathlib import Path
from admin_auth import atomic_write, derive, validate_password, ITERATIONS

SESSION_TTL = 12 * 3600
USER = re.compile(r'[a-zA-Z0-9_.-]{1,40}\Z')

def password_record(password):
    salt=secrets.token_bytes(16)
    return {'salt':salt.hex(),'hash':derive(password,salt),'iterations':ITERATIONS}

def verify_record(record,password):
    return isinstance(password,str) and len(password.encode())<=1024 and hmac.compare_digest(
        derive(password,bytes.fromhex(record['salt']),record['iterations']),record['hash'])

def totp(secret,counter):
    key=base64.b32decode(secret,casefold=True)
    digest=hmac.digest(key,struct.pack('>Q',counter),'sha1')
    offset=digest[-1]&15
    return str((struct.unpack('>I',digest[offset:offset+4])[0]&0x7fffffff)%1000000).zfill(6)

class Accounts:
    def __init__(self,data,primary,viewers):
        self.data=Path(data);self.primary=primary;self.viewers=dict(viewers)
        self.path=self.data/'accounts.json';self.lock=threading.RLock()
        self.records=json.loads(self.path.read_text()) if self.path.exists() else {}
        if not isinstance(self.records,dict):raise ValueError('Invalid account database.')
        self.sessions={};self.pending={};self.failures={}
    def save(self):
        atomic_write(self.path,json.dumps(self.records))
    def role(self,user):
        if user=='admin':return 'admin'
        if user in self.records:return self.records[user].get('role')
        if user in self.viewers:return 'viewer'
        return None
    def list(self):
        with self.lock:
            return [self.profile(u) for u in sorted(set(self.records)|set(self.viewers)|{'admin'})]
    def profile(self,user):
        return {'username':user,'role':self.role(user),'otp_enabled':bool(self.records.get(user,{}).get('otp')),
                'managed':user!='admin' and user in self.records,'legacy':user in self.viewers and user not in self.records}
    def password_ok(self,user,password):
        if not isinstance(password,str) or len(password.encode())>1024:return False
        if user=='admin':return self.primary.verify(password)
        r=self.records.get(user,{})
        if 'password' in r:return verify_record(r['password'],password)
        return user in self.viewers and hmac.compare_digest(password.encode(),self.viewers[user].encode())
    def otp_ok(self,user,code):
        r=self.records.get(user,{})
        if not r.get('otp'):return True
        if not isinstance(code,str):return False
        cnt=int(time.time())//30
        for c in (cnt-1,cnt,cnt+1):
            if c>r.get('last_counter',-1) and re.fullmatch(r'\d{6}',code) and hmac.compare_digest(totp(r['otp'],c),code):
                r['last_counter']=c;self.save();return True
        # Recovery codes are single use, high entropy, stored hashed.
        d=hashlib.sha256(code.strip().encode()).hexdigest()
        if d in r.get('recovery',[]):
            r['recovery'].remove(d);self.save();return True
        return False
    def basic(self,user,password):
        with self.lock:
            return self.role(user) if not self.records.get(user,{}).get('otp') and self.password_ok(user,password) else None
    def login(self,user,password,code,peer):
        with self.lock:
            now=time.time();self.failures={k:v for k,v in self.failures.items() if v[1]>now}
            key=str(peer);count,until=self.failures.get(key,(0,now+300))
            if count>=10:raise ValueError('Too many login attempts. Try again in five minutes.')
            if not isinstance(user,str) or not self.role(user) or not self.password_ok(user,password) or not self.otp_ok(user,code):
                self.failures[key]=(count+1,until);raise ValueError('Invalid username, password or one-time code.')
            self.failures.pop(key,None)
            self.sessions={k:v for k,v in self.sessions.items() if v[1]>now}
            if len(self.sessions)>=256:self.sessions.pop(next(iter(self.sessions)))
            token=secrets.token_urlsafe(32);self.sessions[token]=(user,now+SESSION_TTL)
            return token
    def session(self,token):
        with self.lock:
            row=self.sessions.get(token)
            if row and row[1]>time.time() and self.role(row[0]):return row[0],self.role(row[0])
            self.sessions.pop(token,None);return None
    def revoke(self,user):
        self.sessions={k:v for k,v in self.sessions.items() if v[0]!=user}
    def logout(self,token):
        with self.lock:self.sessions.pop(token,None)
    def create(self,user,role,password,confirmation):
        with self.lock:
            if not isinstance(user,str) or not USER.fullmatch(user) or user.lower()=='admin' or self.role(user):raise ValueError('Choose an unused username (letters, numbers, dot, underscore or hyphen).')
            if role not in ('admin','viewer'):raise ValueError('Choose administrator or viewer.')
            if len(self.records)>=64:raise ValueError('Maximum 64 managed accounts.')
            self.records[user]={'role':role,'password':password_record(validate_password(password,confirmation))};self.save()
    def remove(self,user,actor):
        with self.lock:
            if user=='admin' or user==actor or user in self.viewers or user not in self.records:raise ValueError('Cannot remove this account.')
            del self.records[user];self.save();self.revoke(user)
    def change_password(self,user,current,password,confirmation):
        with self.lock:
            if not self.password_ok(user,current):raise ValueError('Current password is incorrect.')
            password=validate_password(password,confirmation)
            if user=='admin':self.primary.change(current,password,confirmation)
            else:
                r=self.records.setdefault(user,{'role':self.role(user)})
                r['password']=password_record(password);self.save()
            self.revoke(user)
    def begin_otp(self,user,password):
        with self.lock:
            if not self.password_ok(user,password) or self.records.get(user,{}).get('otp'):raise ValueError('Incorrect password or two-factor authentication is already enabled.')
            secret=base64.b32encode(secrets.token_bytes(20)).decode()
            self.pending[user]=(secret,time.time()+300)
            return secret
    def confirm_otp(self,user,code):
        with self.lock:
            secret,expiry=self.pending.get(user,('',0));cnt=int(time.time())//30
            if expiry<time.time() or not isinstance(code,str):raise ValueError('Enrollment expired. Start again.')
            counter=next((x for x in (cnt-1,cnt,cnt+1) if hmac.compare_digest(totp(secret,x),code)),None)
            if counter is None:raise ValueError('Invalid authenticator code.')
            r=self.records.setdefault(user,{'role':self.role(user)})
            codes=[secrets.token_hex(10) for _ in range(8)]
            r.update(otp=secret,last_counter=counter,recovery=[hashlib.sha256(c.encode()).hexdigest() for c in codes])
            self.save();self.pending.pop(user,None);self.revoke(user)
            return codes
    def disable_otp(self,user,password,code):
        with self.lock:
            if not self.password_ok(user,password) or not self.otp_ok(user,code):raise ValueError('Incorrect password or one-time code.')
            r=self.records.get(user,{})
            for k in ('otp','last_counter','recovery'):r.pop(k,None)
            self.save();self.revoke(user)
