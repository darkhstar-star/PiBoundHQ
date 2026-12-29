import base64, io, json, os, tempfile, unittest
from pathlib import Path
from unittest.mock import patch
import server
from admin_auth import AdminAuth

class AdminAuthTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.data=Path(self.tmp.name)
    def tearDown(self):self.tmp.cleanup()

    def test_setup_code_required_and_consumed(self):
        auth=AdminAuth(self.data)
        self.assertFalse(auth.ready())
        code=auth.setup_code()
        self.assertEqual(os.stat(auth.code_path).st_mode&0o777,0o600)
        self.assertEqual(AdminAuth(self.data).setup_code(),code)
        with self.assertRaises(ValueError):auth.enroll('wrong','a-new-password123','a-new-password123')
        with self.assertRaises(ValueError):auth.enroll(code,'short','short')
        with self.assertRaises(ValueError):auth.enroll(code,'a-new-password123','not-the-same-password')
        auth.enroll(code,'a-new-password123','a-new-password123')
        self.assertFalse(auth.code_path.exists())
        self.assertEqual(os.stat(auth.path).st_mode&0o777,0o600)
        self.assertNotIn('a-new-password123',auth.path.read_text())
        self.assertTrue(AdminAuth(self.data).verify('a-new-password123'))
        with self.assertRaises(ValueError):auth.enroll(code,'another-password123','another-password123')

    def test_legacy_password_change_and_precedence(self):
        auth=AdminAuth(self.data,'old-password123')
        self.assertTrue(auth.verify('old-password123'))
        self.assertIsNone(auth.setup_code())
        with self.assertRaises(ValueError):auth.change('wrong','new-password123','new-password123')
        auth.change('old-password123','new-password123','new-password123')
        self.assertFalse(auth.verify('old-password123'))
        self.assertTrue(AdminAuth(self.data,'old-password123').verify('new-password123'))
        self.assertFalse(AdminAuth(self.data,'old-password123').verify('old-password123'))
        self.assertTrue(AdminAuth(self.data).verify('new-password123'))

    def test_malformed_record_fails_closed(self):
        (self.data/'admin-auth.json').write_text('{}')
        with self.assertRaises(ValueError):AdminAuth(self.data,'old-password123')

    def handler(self,path,method,payload=None,user=None,origin=None):
        h=server.Handler.__new__(server.Handler);h.path=path;h.headers={'Host':'test.local'}
        if user:h.headers['Authorization']='Basic '+base64.b64encode(user.encode()).decode()
        if origin:h.headers['Origin']=origin
        raw=json.dumps(payload).encode() if payload is not None else b''
        if payload is not None:h.headers.update({'Content-Type':'application/json','Content-Length':str(len(raw))})
        h.rfile=io.BytesIO(raw);h.wfile=io.BytesIO();h.send_response=lambda status:setattr(h,'status',status);h.send_header=lambda *args:None;h.end_headers=lambda:None
        getattr(h,method)()
        return h.status,h.wfile.getvalue()

    def test_first_run_http_routes_and_change(self):
        with patch.object(server,'DATA',self.data),patch.object(server,'PASSWORD',''),patch.object(server,'ADMIN_AUTH',None),patch.object(server,'VIEWERS',{'viewer':'viewer-password12'}):
            code=server.admin_auth().setup_code()
            self.assertIn(b'Create your admin account',self.handler('/','do_GET')[1])
            self.assertEqual(self.handler('/api/config','do_GET')[0],403)
            data={'code':code,'password':'admin-password12','confirmation':'admin-password12'}
            self.assertEqual(self.handler('/api/setup','do_POST',data,origin='https://foreign.example')[0],403)
            self.assertEqual(self.handler('/api/setup','do_POST',data)[0],201)
            self.assertEqual(self.handler('/api/setup','do_POST',data)[0],409)
            self.assertEqual(self.handler('/','do_GET')[0],401)
            self.assertEqual(self.handler('/api/config','do_GET',user='admin:admin-password12')[0],200)
            change={'current':'admin-password12','password':'next-password12','confirmation':'next-password12'}
            self.assertEqual(self.handler('/api/admin/password','do_POST',change,user='viewer:viewer-password12')[0],403)
            self.assertEqual(self.handler('/api/admin/password','do_POST',change,user='admin:admin-password12',origin='http://foreign.example')[0],403)
            self.assertEqual(self.handler('/api/admin/password','do_POST',change,user='admin:admin-password12')[0],200)
            self.assertEqual(self.handler('/api/config','do_GET',user='admin:admin-password12')[0],401)
            self.assertEqual(self.handler('/api/config','do_GET',user='admin:next-password12')[0],200)
