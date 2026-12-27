"""The rules of scripts/audit_python.py, without asking the network."""
import datetime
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
    def test_scripts_from_other_hosts_have_a_checksum(self):
        html = (Path(settings.BASE_DIR) / "templates/base.html").read_text(encoding="utf-8")
        scripts = re.findall(r"<script[^>]*src=\"https://[^>]*>", html)
        self.assertEqual(len(scripts), 2)
        for tag in scripts:
            with self.subTest(tag=tag):
                self.assertRegex(tag, r'integrity="sha384-[\w+/=]{64}"')
                self.assertIn('crossorigin="anonymous"', tag)


class CdnVersionTests(SimpleTestCase):
    def test_htmx_of_the_page_is_the_version_npm_audit_checks(self):
        root = Path(settings.BASE_DIR)
        checked = json.loads((root / "package.json").read_text())["devDependencies"]["htmx.org"]
        page = (root / "templates" / "base.html").read_text(encoding="utf-8")
        self.assertEqual(re.findall(r"npm/htmx\.org@([^/]+)/", page), [checked])
