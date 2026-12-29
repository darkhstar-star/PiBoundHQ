import os, subprocess, unittest
from unittest.mock import patch
from agent import collect, collect_unbound, control_prefix
from advanced import normalize_report

class AgentDiagnosticTests(unittest.TestCase):
    config={'unbound_control':['unbound-control'],'targets':[]}
    def test_native_success_and_invalid_numbers(self):
        with patch('agent.command',side_effect=['total.num.queries=8\ntotal.num.cachehits=5\nnum.answer.bogus=nan\nmem.cache.rrset=-10\ntotal.num.expired=broken\nsecret=password','version: 1.22.0']):
            report=collect(self.config)
        self.assertEqual(report['unbound_status'],'ok')
        self.assertEqual(report['stats'],{'total.num.queries':8,'total.num.cachehits':5})
        self.assertEqual(report['version'],'version: 1.22.0')
        self.assertEqual(normalize_report(report)['unbound_status'],'ok')
    def test_diagnostics_do_not_break_paths_or_leak_details(self):
        cases=[
            (FileNotFoundError(),'missing-client'),
            (PermissionError(),'permission-denied'),
            (subprocess.CalledProcessError(1,['unbound-control'],stderr='Permission denied for /private/path'),'permission-denied'),
            (subprocess.CalledProcessError(1,['unbound-control'],stderr='Connection refused'),'unreachable'),
            (subprocess.TimeoutExpired(['unbound-control'],10),'timeout'),
            (subprocess.CalledProcessError(1,['unbound-control'],stderr='PRIVATE SECRET'),'control-failed'),
        ]
        for error,status in cases:
            with self.subTest(status=status),patch('agent.command',side_effect=error),patch('agent.query',return_value={'rcode':0,'answers':1,'ms':3}):
                report=collect(dict(self.config,targets=['10.77.42.7#53']))
                self.assertEqual(report['paths'][0]['status'],'healthy')
                self.assertEqual(report['unbound_status'],status)
                self.assertNotIn('PRIVATE',str(report))
                self.assertEqual(normalize_report(report)['unbound_status'],status)
    def test_disabled_invalid_and_legacy(self):
        self.assertEqual(collect_unbound({})[2],'disabled')
        with patch('agent.command',return_value='not statistics'):
            self.assertEqual(collect_unbound(self.config)[2],'invalid-output')
        self.assertEqual(normalize_report({'stats':{'total.num.queries':1}})['unbound_status'],'ok')
        self.assertEqual(normalize_report({'unbound_status':'secret or HTML'})['unbound_status'],'unknown')
        self.assertEqual(normalize_report({'unbound_status':'ok'})['unbound_status'],'invalid-output')
    def test_container_default_and_operator_override(self):
        with patch.dict(os.environ,{'TWINHOLE_UNBOUND_CONTROL_CONFIG':'/app/unbound-client.conf'}):
            self.assertEqual(control_prefix(self.config),['unbound-control','-c','/app/unbound-client.conf'])
            self.assertEqual(control_prefix({'unbound_control':['unbound-control','-c','/own.conf']}),['unbound-control','-c','/own.conf'])
            self.assertEqual(control_prefix({}),[])
