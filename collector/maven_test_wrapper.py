"""
Maven Surefire & JaCoCo report parser.
Extracts Test Pass Rate from target/surefire-reports/TEST-*.xml and
Test Coverage (line & branch %) from target/site/jacoco/jacoco.xml (if present).
"""

from __future__ import annotations

import json
import xml.etree.ElementTree as ET
from pathlib import Path
from typing import Dict, Any


def collect_maven_test_metrics(repo_path: Path, tag: str, raw_dir: Path) -> Dict[str, Any]:
    raw_dir.mkdir(parents=True, exist_ok=True)

    # Parse Surefire XML reports
    tests_total = 0
    failures = 0
    errors = 0
    skipped = 0
    suites = 0
    modules_with_reports = set()

    for xml_path in repo_path.rglob("target/surefire-reports/TEST-*.xml"):
        try:
            tree = ET.parse(xml_path)
            root = tree.getroot()
            tests_total += int(root.attrib.get("tests", 0))
            failures += int(root.attrib.get("failures", 0))
            errors += int(root.attrib.get("errors", 0))
            skipped += int(root.attrib.get("skipped", 0))
            suites += 1
            rel = xml_path.relative_to(repo_path).as_posix()
            modules_with_reports.add(rel.split("/")[0])
        except Exception:
            continue

    executed = max(0, tests_total - skipped)
    passed = max(0, executed - failures - errors)
    pass_rate = round(passed / executed * 100.0, 2) if executed > 0 else None

    # Parse JaCoCo XML reports if available
    line_cov = line_miss = branch_cov = branch_miss = 0
    jacoco_found = 0
    for jpath in repo_path.rglob("target/site/jacoco/jacoco.xml"):
        try:
            tree = ET.parse(jpath)
            root = tree.getroot()
            for counter in root.findall("counter"):
                ctype = counter.attrib.get("type")
                c_cov = int(counter.attrib.get("covered", 0))
                c_mis = int(counter.attrib.get("missed", 0))
                if ctype == "LINE":
                    line_cov += c_cov
                    line_miss += c_mis
                elif ctype == "BRANCH":
                    branch_cov += c_cov
                    branch_miss += c_mis
            jacoco_found += 1
        except Exception:
            continue

    line_total = line_cov + line_miss
    branch_total = branch_cov + branch_miss
    line_cov_pct = round(line_cov / line_total * 100.0, 2) if line_total > 0 else None
    branch_cov_pct = round(branch_cov / branch_total * 100.0, 2) if branch_total > 0 else None

    result = {
        "tool": "maven-surefire / jacoco",
        "tag": tag,
        "surefire_suites": suites,
        "modules_with_reports": sorted(modules_with_reports),
        "tests_total": tests_total,
        "tests_executed": executed,
        "tests_passed": passed,
        "tests_failures": failures,
        "tests_errors": errors,
        "tests_skipped": skipped,
        "test_pass_rate_pct": pass_rate,
        "jacoco_reports_found": jacoco_found,
        "line_coverage_pct": line_cov_pct,
        "branch_coverage_pct": branch_cov_pct,
        "note": (
            "All metrics parsed directly from Maven XML reports."
            if jacoco_found > 0
            else "Surefire parsed if present. JaCoCo XML not found — run `mvn test org.jacoco:jacoco-maven-plugin:prepare-agent org.jacoco:jacoco-maven-plugin:report` to populate line/branch coverage."
        ),
    }

    (raw_dir / f"maven_tests_{tag}.json").write_text(json.dumps(result, indent=2), encoding="utf-8")
    return result
