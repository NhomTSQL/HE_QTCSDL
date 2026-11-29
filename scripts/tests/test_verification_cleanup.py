"""Failure-path checks for the disposable verifier; never starts Docker or SQL."""
import contextlib
import importlib.util
import io
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch


SCRIPT = Path(__file__).resolve().parents[1] / 'verify-isolated.py'
spec = importlib.util.spec_from_file_location('verify_isolated', SCRIPT)
verifier = importlib.util.module_from_spec(spec)
spec.loader.exec_module(verifier)


class VerificationCleanupTests(unittest.TestCase):
    def run_verifier(self, *, cleanup_code=0, cleanup_raises=False, image_code=0):
        def fake_run(args, **kwargs):
            if args[:2] == ['docker', 'port']:
                return subprocess.CompletedProcess(args, 0, '127.0.0.1:15433\n', '')
            if args[:2] == ['docker', 'image']:
                return subprocess.CompletedProcess(args, image_code, '', '')
            if args[:2] == ['docker', 'rm']:
                if cleanup_raises:
                    raise subprocess.TimeoutExpired(args, 180)
                return subprocess.CompletedProcess(args, cleanup_code, '', 'cleanup unavailable' if cleanup_code else '')
            return subprocess.CompletedProcess(args, 0, '', '')

        with TemporaryDirectory() as directory:
            root = Path(directory)
            canonical = root / 'database' / 'canonical'
            canonical.mkdir(parents=True)
            for number in range(1, 20):
                (canonical / f'{number:02}_fixture.sql').write_text('-- fixture', encoding='utf-8')
            with patch.object(verifier, 'ROOT', root), patch.object(verifier.sys, 'argv', [str(SCRIPT)]), \
                 patch.object(verifier.subprocess, 'run', side_effect=fake_run), contextlib.redirect_stdout(io.StringIO()):
                return verifier.main()

    def test_cleanup_nonzero_makes_verification_fail(self):
        self.assertEqual(self.run_verifier(cleanup_code=1), 1)

    def test_cleanup_timeout_makes_verification_fail(self):
        self.assertEqual(self.run_verifier(cleanup_raises=True), 1)

    def test_successful_cleanup_preserves_success(self):
        self.assertEqual(self.run_verifier(), 0)

    def test_verification_failure_is_not_masked(self):
        self.assertEqual(self.run_verifier(image_code=1), 1)


if __name__ == '__main__':
    unittest.main()
