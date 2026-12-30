import base64, io, json, os, tempfile, time, unittest
from pathlib import Path
from unittest.mock import patch
from admin_auth import AdminAuth
from accounts import Accounts, totp
from operations import Operations, hardware, target, recursion
import server

class AccountTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.data=Path(self.tmp.name)
        self.auth=AdminAuth(self.data,'admin-password12');self.a=Accounts(self.data,self.auth,{'legacy':'legacy-password12'})
    def tearDown(self):self.tmp.cleanup()
    def test_persistent_accounts_and_revocation(self):
        self.a.create('reader','viewer','reader-password12','reader-password12')
        self.assertEqual(self.a.basic('reader','reader-password12'),'viewer')
        t=self.a.login('reader','reader-password12','','local')
        self.assertEqual(self.a.session(t),('reader','viewer'))
        self.a.change_password('reader','reader-password12','new-password12','new-password12')
        self.assertIsNone(self.a.session(t))
        b=Accounts(self.data,self.auth,{'legacy':'legacy-password12'})
        self.assertEqual(b.basic('reader','new-password12'),'viewer')
        self.assertEqual(b.basic('legacy','legacy-password12'),'viewer')
        self.assertNotIn('new-password12',self.a.path.read_text())
        self.assertEqual(os.stat(self.a.path).st_mode&0o777,0o600)
        with self.assertRaises(ValueError):b.remove('admin','reader')
    def test_totp_replay_basic_block_and_recovery(self):
        with patch('accounts.time.time',return_value=1800000000):
            secret=self.a.begin_otp('admin','admin-password12')
            code=totp(secret,1800000000//30)
            recovery=self.a.confirm_otp('admin',code)
            self.assertEqual(len(recovery),8)
            self.assertIsNone(self.a.basic('admin','admin-password12'))
            with self.assertRaises(ValueError):self.a.login('admin','admin-password12',code,'local')
            t=self.a.login('admin','admin-password12',recovery[0],'local')
            self.assertEqual(self.a.session(t),('admin','admin'))
            with self.assertRaises(ValueError):self.a.login('admin','admin-password12',recovery[0],'local')
            self.assertNotIn(recovery[0],self.a.path.read_text())
            self.a.disable_otp('admin','admin-password12',recovery[1])
            self.assertIsNone(self.a.session(t))
            self.assertEqual(self.a.basic('admin','admin-password12'),'admin')
    def test_rfc_totp_vector(self):
        self.assertEqual(totp(base64.b32encode(b'12345678901234567890').decode(),1),'287082')
    def test_http_viewer_cannot_mutate(self):
        self.a.create('reader','viewer','reader-password12','reader-password12')
        def req(path,method,payload=None,cookie=None):
            h=server.Handler.__new__(server.Handler);h.path=path;h.headers={'Host':'test.local'}
            if cookie:h.headers['Cookie']='pibound_session='+cookie
            raw=json.dumps(payload).encode() if payload is not None else b''
            if payload is not None:h.headers.update({'Content-Type':'application/json','Content-Length':str(len(raw))})
            h.rfile=io.BytesIO(raw);h.wfile=io.BytesIO();h.send_response=lambda status:setattr(h,'status',status);h.send_header=lambda *args:None;h.end_headers=lambda:None
            getattr(h,method)();return h.status
        with patch.object(server,'DATA',self.data),patch.object(server,'PASSWORD','admin-password12'),patch.object(server,'ADMIN_AUTH',self.auth),patch.object(server,'ACCOUNTS',self.a),patch.object(server,'VIEWERS',self.a.viewers):
            t=self.a.login('reader','reader-password12','','local')
            self.assertEqual(req('/api/profile','do_GET',cookie=t),200)
            self.assertEqual(req('/api/accounts','do_GET',cookie=t),403)
            self.assertEqual(req('/api/accounts/create','do_POST',{},t),403)
            self.assertEqual(req('/api/operations','do_POST',{},t),403)
            self.assertEqual(req('/api/profile/logout','do_POST',{},t),200)
            self.assertEqual(req('/api/profile','do_GET',cookie=t),401)

class OperationsTests(unittest.TestCase):
    def test_target_family_and_no_public_probe(self):
        self.assertEqual(target('192.168.1.1#53',4),'192.168.1.1#53')
        self.assertEqual(target('fd00::1#53',6),'[fd00::1]#53')
        for v,f in [('8.8.8.8',4),('192.168.1.1',6)]:
            with self.assertRaises(ValueError):target(v,f)
    def test_hardware_unknown_and_thresholds(self):
        self.assertEqual(hardware(None,{}),{'temperature':None,'ram':None,'disk':None})
        self.assertEqual(hardware({'system':{'memory':{'ram':{'total':100,'used':95}}}},{'sensors':{'cpu_temp':82}}),{'temperature':82,'ram':95,'disk':None})
    def test_recursion_expected_negative(self):
        with patch('operations.query',return_value={'rcode':3}):self.assertEqual(recursion('192.168.1.1',53),'healthy')
        with patch('operations.query',return_value={'rcode':2}):self.assertEqual(recursion('192.168.1.1',53),'failed')
    def test_maintenance_and_sampled_availability(self):
        with tempfile.TemporaryDirectory() as d:
            a=Operations(d);url='http://pi.local'
            a.update({'server':url,'maintenance_minutes':30},[url])
            self.assertTrue(Operations(d).muted(url))
            a.update({'server':url,'maintenance_minutes':0},[url])
            self.assertFalse(a.muted(url))
            with a.db() as db:
                stamp=int(time.time())
                db.executemany('INSERT INTO samples VALUES(?,?,?,?)',[(stamp-60,url,'api',1),(stamp,url,'api',0)])
                self.assertEqual(a.uptime(db,url,stamp)['1']['api'],{'percent':50.0,'samples':2})
