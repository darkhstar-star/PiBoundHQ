"""Initial admin enrollment and password management. No shared default."""
import hashlib
import hmac
import json
import os
import secrets
import threading
from pathlib import Path

ITERATIONS = 600_000

def validate_password(password, confirmation):
    if not isinstance(password,str) or not isinstance(confirmation,str) or password!=confirmation:
        raise ValueError('Passwords do not match.')
    if not 12<=len(password)<=256 or len(password.encode())>1024:
        raise ValueError('Use a password of 12–256 characters.')
    return password

def atomic_write(path, data):
    path.parent.mkdir(parents=True,exist_ok=True)
    tmp=path.with_name(path.name+'.'+secrets.token_hex(8)+'.tmp')
    fd=os.open(tmp,os.O_WRONLY|os.O_CREAT|os.O_EXCL,0o600)
    try:
        with os.fdopen(fd,'w') as f:
            f.write(data);f.flush();os.fsync(f.fileno())
        tmp.replace(path)
    finally:
        if tmp.exists():tmp.unlink()

def derive(password,salt,iterations=ITERATIONS):
    return hashlib.pbkdf2_hmac('sha256',password.encode(),salt,iterations).hex()

class AdminAuth:
    def __init__(self,data,legacy=''):
        self.data=Path(data);self.legacy=legacy;self.lock=threading.RLock()
        self.path=self.data/'admin-auth.json';self.code_path=self.data/'setup-code'
        self.record=None;self.cache_key=secrets.token_bytes(32);self.cached=None
        if self.path.exists():
            r=json.loads(self.path.read_text())
            if r.get('algorithm')!='pbkdf2-sha256' or r.get('iterations')!=ITERATIONS or len(bytes.fromhex(r['salt']))!=16 or len(bytes.fromhex(r['hash']))!=32:
                raise ValueError('Invalid admin credential storage. Restore a protected backup.')
            self.record=r
        elif legacy and len(legacy)<12:
            raise ValueError('Existing DASHBOARD_PASSWORD must be at least 12 characters.')
    def ready(self):
        with self.lock:return self.record is not None or bool(self.legacy)
    def setup_code(self):
        with self.lock:
            if self.ready():return None
            if not self.code_path.exists():atomic_write(self.code_path,secrets.token_urlsafe(24)+'\n')
            return self.code_path.read_text().strip()
    def verify(self,password):
        if not isinstance(password,str) or len(password.encode())>1024:return False
        with self.lock:
            if self.record:
                tag=hmac.digest(self.cache_key,password.encode(),'sha256')
                if self.cached is not None and hmac.compare_digest(tag,self.cached):return True
                ok=hmac.compare_digest(derive(password,bytes.fromhex(self.record['salt'])),self.record['hash'])
                if ok:self.cached=tag
                return ok
            return bool(self.legacy) and hmac.compare_digest(password.encode(),self.legacy.encode())
    def _save(self,password):
        salt=secrets.token_bytes(16)
        record={'algorithm':'pbkdf2-sha256','iterations':ITERATIONS,'salt':salt.hex(),'hash':derive(password,salt)}
        atomic_write(self.path,json.dumps(record))
        self.record=record;self.cached=None
    def enroll(self,code,password,confirmation):
        with self.lock:
            if self.ready():raise ValueError('Initial setup is already complete.')
            expected=self.setup_code()
            if not isinstance(code,str) or not hmac.compare_digest(code.encode(),expected.encode()):raise ValueError('Invalid setup code. Check local container logs.')
            self._save(validate_password(password,confirmation))
            self.code_path.unlink(missing_ok=True)
    def change(self,current,password,confirmation):
        with self.lock:
            if not self.verify(current):raise ValueError('Current admin password is incorrect.')
            password=validate_password(password,confirmation)
            if self.verify(password):raise ValueError('Choose a different password.')
            self._save(password)
