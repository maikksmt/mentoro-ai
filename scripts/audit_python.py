"""
Checks the pinned Python packages (requirements.txt) for known vulnerabilities.

    python scripts/audit_python.py

Fails when pip-audit finds something, when it cannot do its work, and when an
exception in scripts/audit_exceptions.toml has passed its date or is no longer
needed. Exceptions are decided by the maintainer, see docs/SECURITY_CHECKS.md.
"""
from __future__ import annotations

import datetime
import json
import subprocess  # nosec B404
import sys
import tomllib
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
EXCEPTIONS = ROOT / "scripts" / "audit_exceptions.toml"
REQUIREMENTS = ROOT / "requirements.txt"


def run_pip_audit() -> list[dict]:
    """The packages pip-audit has looked at; raises when the audit is incomplete."""
    # --no-deps: requirements.txt names every package, also the indirect ones.
    # osv: knows advisories that are missing in the data of PyPI.
    result = subprocess.run(  # nosec B603  # fixed arguments, no shell
        [sys.executable, "-m", "pip_audit", "--strict", "--requirement", str(REQUIREMENTS),
         "--no-deps", "--disable-pip", "--vulnerability-service", "osv", "--progress-spinner", "off", "--format", "json", "--aliases", "on"],
        capture_output=True, text=True, check=False,
    )
    # 0: nothing found, 1: something found - or an error, then without a report.
    try:
        packages = json.loads(result.stdout)["dependencies"]
    except (ValueError, KeyError):
        raise SystemExit(f"The audit itself failed (exit code {result.returncode}):\n{result.stderr}") from None
    pinned = sum("==" in line for line in REQUIREMENTS.read_text().splitlines() if not line.startswith((" ", "#")))
    if len(packages) != pinned or any("vulns" not in package for package in packages):
        raise SystemExit(f"The audit is incomplete: {len(packages)} of {pinned} packages.\n{result.stderr}")
    return packages


def evaluate(packages: list[dict], exceptions: list[dict], today: datetime.date) -> tuple[list[str], list[str]]:
    """Problems that fail the check, and notes on accepted vulnerabilities."""
    problems, notes, used = [], [], set()
    for package in packages:
        for vulnerability in package["vulns"]:
            names = {vulnerability["id"], *vulnerability.get("aliases", [])}
            label = f"{package['name']} {package['version']}: {', '.join(sorted(names))}"
            exception = next((e for e in exceptions if e["id"] in names and e["package"] == package["name"]), None)
            if exception is None:
                fixed = ", ".join(vulnerability["fix_versions"]) or "no fixed version yet"
                problems.append(f"{label} (fixed in: {fixed})")
                continue
            used.add(exception["id"])
            if vulnerability["fix_versions"]:
                problems.append(f"{label}: a fix exists now ({', '.join(vulnerability['fix_versions'])}), update instead")
            elif today > exception["review_by"]:
                problems.append(f"{label}: the exception ended on {exception['review_by']}, decide again")
            else:
                notes.append(f"{label}: accepted until {exception['review_by']}: {exception['reason']}")
    problems += [
        f"The exception for {e['id']} ({e['package']}) is no longer needed, remove it"
        for e in exceptions if e["id"] not in used
    ]
    return problems, notes


def main() -> int:
    exceptions = tomllib.loads(EXCEPTIONS.read_text(encoding="utf-8")).get("exception", [])
    packages = run_pip_audit()
    problems, notes = evaluate(packages, exceptions, datetime.datetime.now(tz=datetime.UTC).date())
    for note in notes:
        print(f"accepted  {note}")
    for problem in problems:
        print(f"PROBLEM   {problem}")
    print(f"{len(packages)} packages checked, {len(problems)} problems.")
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
