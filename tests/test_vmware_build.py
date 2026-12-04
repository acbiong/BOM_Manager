"""Desktop recovery and artifact identity checks do not require VMware in CI."""
import unittest
import sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from unittest.mock import patch
from tools import vmware_build as vm

class VmBuildTests(unittest.TestCase):
    def test_focus_is_reacquired_and_verified_before_input(self):
        replies=iter(['100','VM','other','200','VM','200'])
        with patch.object(vm,'output',side_effect=lambda args:next(replies)),patch.object(vm,'run') as run,patch.object(vm.time,'sleep'):
            self.assertEqual(vm.focus_desktop('VM'),'200')
        self.assertEqual(len(run.call_args_list),2)
        self.assertIn('windowraise',run.call_args.args[0])
        self.assertNotIn('key',str(run.call_args_list))

    def test_focus_failure_never_types_to_another_application(self):
        replies=iter(['100','VM','other']*3)
        with patch.object(vm,'output',side_effect=lambda args:next(replies)),patch.object(vm,'run') as run,patch.object(vm.time,'sleep'):
            with self.assertRaises(RuntimeError):vm.focus_desktop('VM')
        self.assertNotIn('key',str(run.call_args_list))

    def test_result_rejects_stale_job_failure_and_path_escape(self):
        status=dict(job='j',commit='c',version='v',state='success',exe='BOM.exe')
        self.assertEqual(vm.validate_result(status,'j','c','v'),'BOM.exe')
        for changes in ({'job':'old'},{'commit':'old'},{'version':'old'},{'state':'failed'}, {'exe':'../bad.exe'},{'exe':r'..\bad.exe'}):
            with self.subTest(changes=changes),self.assertRaises(RuntimeError):
                vm.validate_result(dict(status,**changes),'j','c','v')
