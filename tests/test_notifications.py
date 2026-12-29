from pathlib import Path
from unittest.mock import patch, MagicMock
import unittest
import tempfile
import json
import os
from notifications import Mailer, send_email, validate, DEFAULTS
from test_offline import OfflineTests
from test_dashboard import d

SETTINGS={'enabled':True,'host':'smtp.example.test','sender':'alert@example.test','recipients':['me@example.test'],
          'username':'alert@example.test','password':'private-test-password','failure_checks':2,'recovery_checks':2}

class NotificationTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory()
        self.m=Mailer(Path(self.temp.name))
        self.m.update(SETTINGS)
    def tearDown(self):
        self.temp.cleanup()
    def test_password_not_returned_and_secure_config(self):
        self.assertNotIn('private-test-password',json.dumps(self.m.public()))
        self.assertTrue(self.m.public()['has_password'])
        self.assertEqual(os.stat(self.m.config_path).st_mode&0o777,0o600)
        self.m.update({'password':None})
        self.assertEqual(self.m.config()['password'],'private-test-password')
    def test_delay_dedup_and_recovery_persist_across_restart(self):
        fail=[('dns|192.168.1.1#53','failed','Unbound')]
        good=[('dns|192.168.1.1#53','healthy','Unbound')]
        with patch('notifications.send_email') as send:
            self.m.evaluate(fail+fail,1000);send.assert_not_called()
            self.m.evaluate(fail,1030);self.assertEqual(send.call_count,1)
            self.m.evaluate(fail,1060);self.assertEqual(send.call_count,1)
            self.m=Mailer(Path(self.temp.name));self.m.evaluate(fail,1090);self.m.evaluate(fail,1120)
            self.assertEqual(send.call_count,1)
            self.m.evaluate(good,1150);self.assertEqual(send.call_count,1)
            self.m.evaluate(good,1180);self.assertEqual(send.call_count,2)
            self.assertIn('RECOVERED',send.call_args.args[2])
    def test_missing_result_breaks_consecutive_failures(self):
        fail=[('p|api','offline','Pi-hole')]
        with patch('notifications.send_email') as send:
            self.m.evaluate(fail,1000);self.m.evaluate([],1030);self.m.evaluate(fail,1060)
            send.assert_not_called()
    def test_failed_delivery_retried_after_cooldown(self):
        fail=[('p|blocking','disabled','Pi-hole blocking')]
        with patch('notifications.send_email',side_effect=[OSError(),None]) as send:
            self.m.evaluate(fail,1000);self.m.evaluate(fail,1030);self.m.evaluate(fail,1060)
            self.assertEqual(send.call_count,1);self.assertTrue(self.m.public()['delivery']['last_error'])
            self.m.evaluate(fail,1150);self.assertEqual(send.call_count,2)
            self.assertIsNone(self.m.public()['delivery']['last_error'])
    def test_incident_survives_smtp_failure_and_recovery(self):
        fail=[('dns|192.168.1.2#5335','failed','Unbound 2')]
        good=[('dns|192.168.1.2#5335','healthy','Unbound 2')]
        with patch('notifications.send_email',side_effect=[OSError(),None]) as send:
            self.m.evaluate(fail,1000);self.m.evaluate(fail,1010)
            self.assertEqual(self.m.public()['pending_count'],1)
            self.m.evaluate(good,1020);self.m.evaluate(good,1030)
            self.assertEqual(self.m.public()['pending_count'],2)
            self.m.evaluate(good,1130)
            self.assertEqual(send.call_count,2)
            self.assertIn('PROBLEM',send.call_args.args[2])
            self.assertIn('RECOVERED',send.call_args.args[2])
            self.assertEqual(self.m.public()['pending_count'],0)
    def test_queued_incident_survives_restart(self):
        fail=[('p|api','offline','Pi-hole')]
        with patch('notifications.send_email',side_effect=OSError()):
            self.m.evaluate(fail,1000);self.m.evaluate(fail,1010)
        self.m=Mailer(Path(self.temp.name))
        with patch('notifications.send_email') as send:
            self.m.evaluate([],1020)
            send.assert_called_once()
            self.assertIn('PROBLEM',send.call_args.args[2])
    def test_direct_and_unused_manual_upstreams_are_checked_when_api_offline(self):
        client=MagicMock()
        client.config={'url':'http://pi','name':'Pi-hole 2','expected_upstreams':['192.168.100.14#5335'],'dns_target':'192.168.100.14#53'}
        client.get.side_effect=OSError()
        with patch.object(d,'probe',return_value={'status':'failed'}) as probe:
            checks=d.alert_checks([client],{},self.m.public())
        states={key:status for key,status,_ in checks}
        self.assertEqual(states['http://pi|api'],'offline')
        self.assertEqual(states['dns|192.168.100.14#5335'],'failed')
        self.assertEqual(states['dns|pihole|http://pi'],'failed')
        self.assertEqual(probe.call_count,2)
        with patch('notifications.send_email') as send:
            self.m.evaluate(checks,1000);self.m.evaluate(checks,1010)
            send.assert_called_once()
            self.assertIn('192.168.100.14#5335',send.call_args.args[2])
    def test_disabled_default_and_selected_alerts(self):
        self.m.update({'dns_alerts':False})
        with patch('notifications.send_email') as send:
            for t in (1000,1030):self.m.evaluate([('dns|a','failed','DNS')],t)
            send.assert_not_called()
            self.m.update({'enabled':False})
            for t in (1060,1090):self.m.evaluate([('p|api','offline','API')],t)
            send.assert_not_called()
    def test_starttls_before_login_and_envelope(self):
        c=validate(SETTINGS)
        with patch('notifications.smtplib.SMTP') as cls:
            smtp=cls.return_value.__enter__.return_value
            smtp.send_message.return_value={}
            send_email(c,'Test','Body')
            calls=[x[0] for x in smtp.method_calls]
            self.assertLess(calls.index('starttls'),calls.index('login'))
            self.assertEqual(smtp.send_message.call_args.kwargs['to_addrs'],['me@example.test'])
        with patch('notifications.smtplib.SMTP_SSL') as cls:
            smtp=cls.return_value.__enter__.return_value;smtp.send_message.return_value={}
            send_email(c|{'security':'tls','port':465},'Test','Body')
            smtp.starttls.assert_not_called()
    def test_reject_insecure_or_injected_settings(self):
        for bad in ({'security':'plain'},{'sender':'a@x\nBcc: b@y'},{'recipients':['a@x,b@y']},{'port':0},{'host':'https://mail.example.test'}):
            with self.assertRaises(ValueError):validate(SETTINGS|bad)

class NotificationEndpoints(unittest.TestCase):
    setUp=OfflineTests.setUp
    tearDown=OfflineTests.tearDown
    handler=OfflineTests.handler
    def test_notification_status_requires_auth(self):
        h=self.handler('/api/notifications',auth=False);h.do_GET();self.assertEqual(h.status,401)
        h=self.handler('/api/notifications');h.do_GET();self.assertEqual(h.status,200)
        r=json.loads(h.wfile.getvalue());self.assertNotIn('password',r);self.assertFalse(r['enabled'])

del OfflineTests
