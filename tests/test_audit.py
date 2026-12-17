import importlib.util
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'src'))
from at_businessid_validation_claim_audit.audit import audit, claims, evidence, prose


class AuditTests(unittest.TestCase):
    def test_claims(self):
        for text in ('We validate Austria business ID.', 'Austrian business ID verification works.',
                     'Firmenbuchnummer checking works.', 'Check Austrian business ID',
                     'We validate Austrian company register number.'):
            self.assertEqual(claims(text), (True, False), text)
        self.assertEqual(claims('We do not validate Austrian business ID.'), (False, True))
        self.assertEqual(claims('No Austrian business ID checking; verify Austrian business ID.'), (True, True))
        self.assertEqual(claims(prose('```python\nvalidate Austrian business ID\n```\n~~~\ncheck Austrian business ID\n~~~')), (False, False))
        self.assertEqual(claims('Check the ice in the glass.'), (False, False))

    def test_evidence(self):
        for source in ('import stdnum.at.businessid\nstdnum.at.businessid.validate(x)',
                       'import stdnum.at.businessid as p\np.is_valid(x)',
                       'from stdnum.at import businessid as p\np.is_valid(x)',
                       'from stdnum.at.businessid import validate as check\ncheck(x)',
                       'from custom import is_valid_businessid\nis_valid_businessid(x)',
                       'obj.check_businessid(x)', 'verify_businessid(x)', 'validate_at_businessid(x)'):
            self.assertTrue(evidence(source), source)
        for source in ('from stdnum.at.businessid import validate\nvalidate = other\nvalidate(x)',
                       'from stdnum.at import businessid\nbusinessid: object = other\nbusinessid.validate(x)',
                       'from stdnum.at.businessid import validate as validate_businessid\nvalidate_businessid = other\nvalidate_businessid(x)',
                       'def validate(x): pass\nvalidate(x)', 'import stdnum.fi.businessid\nstdnum.fi.businessid.validate(x)', 'broken !'):
            self.assertFalse(evidence(source), source)

    def test_findings_and_cli(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            (root / 'README.md').write_text('We validate Austrian business ID.\n')
            self.assertEqual(audit(root)['findings'][0]['severity'], 'HIGH')
            (root / 'tests').mkdir()
            (root / 'tests/test_sample.py').write_text('from stdnum.at.businessid import validate\nvalidate(x)\n')
            self.assertEqual(audit(root)['findings'][0]['severity'], 'MEDIUM')
            cmd = [sys.executable, '-m', 'at_businessid_validation_claim_audit', 'audit', temp]
            env = dict(os.environ, PYTHONPATH=str(ROOT / 'src'))
            def run(*args):
                return subprocess.run(cmd + list(args), env=env, text=True, capture_output=True)
            finding = 'documented-at-businessid-validation-claim-false'
            self.assertEqual(run().returncode, 2)
            self.assertEqual(run('--fail-on', finding).returncode, 1)
            self.assertEqual(run('--ignore', finding).returncode, 0)
            self.assertEqual(json.loads(run('--json', '--verbose').stdout)['findings'][0]['id'], finding)
            (root / 'app.py').write_text('from stdnum.at.businessid import is_valid\nis_valid(x)\n')
            (root / 'README.md').write_text('It does not validate Austrian business ID.\n')
            self.assertEqual(audit(root)['findings'][0]['id'], 'documented-no-at-businessid-validation-claim-false')
            self.assertEqual(audit(root)['findings'][0]['severity'], 'HIGH')
            self.assertEqual(run().returncode, 2)
            self.assertEqual(run('--bad').returncode, 1)
            self.assertEqual(subprocess.run([sys.executable, '-m', 'at_businessid_validation_claim_audit', 'audit', str(root / 'missing')], env=env, capture_output=True).returncode, 1)

    def test_self_audit(self):
        self.assertFalse(audit(ROOT)['findings'])
        self.assertEqual(claims(prose((ROOT / 'README.md').read_text())), (False, False))

    def test_version(self):
        env = dict(os.environ, PYTHONPATH=str(ROOT / 'src'))
        result = subprocess.run([sys.executable, '-m', 'at_businessid_validation_claim_audit', '--version'], env=env, text=True, capture_output=True)
        self.assertEqual((result.returncode, result.stdout.strip()), (0, '0.1.0'))


@unittest.skipUnless(importlib.util.find_spec('stdnum'), 'python-stdnum not installed')
class LiveFacts(unittest.TestCase):
    def test_businessid(self):
        from stdnum.at import businessid
        from stdnum.exceptions import InvalidFormat
        for name in ('validate', 'is_valid', 'compact'):
            self.assertTrue(callable(getattr(businessid, name)))
        for name in ('format', 'calc_check_digit', 'info', 'split', 'mask', 'checksum'):
            self.assertFalse(hasattr(businessid, name))
        for value in ('FN 122119m', '122119m', 'fn122119m', 'Fn-122119m',
                      ' 122119m ', '122-119m', '122.119/m', '122119 m', '-122119m-'):
            with self.subTest(value=value):
                self.assertEqual(businessid.compact(value), '122119m')
                self.assertEqual(businessid.validate(value), '122119m')
                self.assertTrue(businessid.is_valid(value))
        for value in ('1a', '0a', '123456789z'):
            self.assertEqual(businessid.validate(value), value)
            self.assertTrue(businessid.is_valid(value))
        for value in ('122119M', 'FN122119M', 'm123123', 'abc', '', '122119',
                      '122119mm', '12a34', 'FN', 'FN m', 'FN FN 122119m', '12345ä'):
            with self.subTest(value=value):
                with self.assertRaises(InvalidFormat):
                    businessid.validate(value)
                self.assertFalse(businessid.is_valid(value))


if __name__ == '__main__':
    unittest.main()
