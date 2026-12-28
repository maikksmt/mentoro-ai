"""The rules of scripts/audit_python.py, without asking the network."""
import base64
import datetime
import hashlib
import importlib.util
import json
import re
import subprocess
from pathlib import Path
from unittest import mock

from django.conf import settings
from django.test import SimpleTestCase

SCRIPT = Path(settings.BASE_DIR) / "scripts" / "audit_python.py"
spec = importlib.util.spec_from_file_location("audit_python", SCRIPT)
audit = importlib.util.module_from_spec(spec)
spec.loader.exec_module(audit)

TODAY = datetime.date(2027, 1, 10)


def package(*fix_versions):
    vulnerability = {"id": "PYSEC-1", "aliases": ["CVE-1"], "fix_versions": list(fix_versions)}
    return [{"name": "pillow", "version": "1.0", "vulns": [vulnerability]}]


def exception(**changes):
    return [{"package": "pillow", "id": "CVE-1", "review_by": datetime.date(2027, 3, 31), "reason": "r", **changes}]


class AuditRulesTests(SimpleTestCase):
    def test_a_vulnerability_fails(self):
        problems, _ = audit.evaluate(package("1.1"), [], TODAY)
        self.assertIn("fixed in: 1.1", problems[0])

    def test_an_exception_holds_until_its_date(self):
        problems, notes = audit.evaluate(package(), exception(), TODAY)
        self.assertEqual((len(problems), len(notes)), (0, 1))
        problems, _ = audit.evaluate(package(), exception(review_by=datetime.date(2027, 1, 9)), TODAY)
        self.assertEqual(len(problems), 1)

    def test_an_exception_ends_when_a_fix_exists(self):
        problems, _ = audit.evaluate(package("1.1"), exception(), TODAY)
        self.assertEqual(len(problems), 1)

    def test_an_exception_is_for_one_package_only_and_must_be_needed(self):
        problems, _ = audit.evaluate(package(), exception(package="django"), TODAY)
        self.assertEqual(len(problems), 2)

    def test_a_failed_or_incomplete_audit_is_no_success(self):
        for output in ("", '{"dependencies": []}'):
            result = subprocess.CompletedProcess([], 0, stdout=output, stderr="offline")
            with self.subTest(output=output), mock.patch.object(audit.subprocess, "run", return_value=result):
                with self.assertRaises(SystemExit) as caught:
                    audit.run_pip_audit()
                self.assertIn("offline", str(caught.exception.code))


class DeliveredScriptsTests(SimpleTestCase):
    """htmx and Klaro lie in static/js; docs/SECURITY_CHECKS.md says where they come from."""

    ROOT = Path(settings.BASE_DIR)

    def test_pages_load_no_script_from_another_host(self):
        page = (self.ROOT / "templates/base.html").read_text(encoding="utf-8")
        self.assertEqual(re.findall(r"<script[^>]*src=\"(?:https?:)?//[^>]*>", page), [])

    def test_the_files_are_the_published_ones(self):
        for name, checksum in {
            "js/htmx.min.js": "/TgkGk7p307TH7EXJDuUlgG3Ce1UVolAOFopFekQkkXihi5u/6OCvVKyz1W+idaz",
            "js/klaro/klaro.js": "rVRC46lTERibmjDTC2gTrwxUkuDGs4MgOkxWDvRT57/guCeQkwzwItLmcXHSs7jv",
        }.items():
            with self.subTest(name=name):
                digest = hashlib.sha384((self.ROOT / "static" / name).read_bytes()).digest()
                self.assertEqual(base64.b64encode(digest).decode(), checksum)

    def test_htmx_is_the_version_npm_audit_checks(self):
        checked = json.loads((self.ROOT / "package.json").read_text())["devDependencies"]["htmx.org"]
        self.assertIn(f'version:"{checked}"', (self.ROOT / "static/js/htmx.min.js").read_text(encoding="utf-8"))
