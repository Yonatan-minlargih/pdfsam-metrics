"""
Maven Surefire & JaCoCo report parser.
Extracts aggregate AND per-module Test Pass Rate from target/surefire-reports/TEST-*.xml
and Test Coverage (line & branch %) from target/site/jacoco/jacoco.xml, plus execution metadata
and top failure/error root causes so module-level claims are 100% auditable.
"""

from __future__ import annotations

import json
import xml.etree.ElementTree as ET
from collections import Counter
from pathlib import Path
from typing import Dict, Any, List


def _module_key(repo_path: Path, report_path: Path) -> str:
    rel = report_path.relative_to(repo_path).as_posix()
    parts = rel.split("/")
    if parts[0] == "pdfsam-tools" and len(parts) > 1:
        return f"{parts[0]}/{parts[1]}"
    return parts[0]


def collect_maven_test_metrics(
    repo_path: Path,
    tag: str,
    raw_dir: Path,
    metadata: Dict[str, Any] | None = None,
) -> Dict[str, Any]:
    raw_dir.mkdir(parents=True, exist_ok=True)

    tests_total = failures = errors = skipped = suites = 0
    per_module: Dict[str, Dict[str, Any]] = {}
    failure_causes: List[Dict[str, str]] = []
    cause_counter: Counter = Counter()

    for xml_path in sorted(repo_path.rglob("target/surefire-reports/TEST-*.xml")):
        try:
            root = ET.parse(xml_path).getroot()
            t = int(root.attrib.get("tests", 0))
            f = int(root.attrib.get("failures", 0))
            e = int(root.attrib.get("errors", 0))
            sk = int(root.attrib.get("skipped", 0))
            mod = _module_key(repo_path, xml_path)
            suite_name = root.attrib.get("name", xml_path.stem).split(".")[-1]

            tests_total += t
            failures += f
            errors += e
            skipped += sk
            suites += 1

            ms = per_module.setdefault(mod, {
                "module": mod,
                "suites": 0,
                "tests_total": 0,
                "tests_skipped": 0,
                "tests_failures": 0,
                "tests_errors": 0,
                "jacoco_line_covered": 0,
                "jacoco_line_missed": 0,
                "jacoco_branch_covered": 0,
                "jacoco_branch_missed": 0,
            })
            ms["suites"] += 1
            ms["tests_total"] += t
            ms["tests_skipped"] += sk
            ms["tests_failures"] += f
            ms["tests_errors"] += e

            if f > 0 or e > 0:
                for tc in root.findall("testcase"):
                    for ch in list(tc.findall("failure")) + list(tc.findall("error")):
                        etype = (ch.attrib.get("type") or ch.tag).split(".")[-1]
                        msg = (ch.attrib.get("message") or "").replace("\n", " ").strip()[:160]
                        cause_counter[(mod, etype, msg[:100])] += 1
                        if len(failure_causes) < 50:
                            failure_causes.append({
                                "module": mod,
                                "suite": suite_name,
                                "test": tc.attrib.get("name", ""),
                                "kind": ch.tag,
                                "type": etype,
                                "message": msg,
                            })
        except Exception:
            continue

    executed = max(0, tests_total - skipped)
    passed = max(0, executed - failures - errors)
    pass_rate = round(passed / executed * 100.0, 2) if executed > 0 else None

    # Parse JaCoCo XML reports
    line_cov = line_miss = branch_cov = branch_miss = 0
    jacoco_found = 0
    for jpath in sorted(repo_path.rglob("target/site/jacoco/jacoco.xml")):
        try:
            root = ET.parse(jpath).getroot()
            mod = _module_key(repo_path, jpath)
            lc = lm = bc = bm = 0
            for counter in root.findall("counter"):
                ctype = counter.attrib.get("type")
                c_cov = int(counter.attrib.get("covered", 0))
                c_mis = int(counter.attrib.get("missed", 0))
                if ctype == "LINE":
                    lc += c_cov
                    lm += c_mis
                elif ctype == "BRANCH":
                    bc += c_cov
                    bm += c_mis
            line_cov += lc
            line_miss += lm
            branch_cov += bc
            branch_miss += bm
            jacoco_found += 1

            ms = per_module.setdefault(mod, {
                "module": mod,
                "suites": 0,
                "tests_total": 0,
                "tests_skipped": 0,
                "tests_failures": 0,
                "tests_errors": 0,
                "jacoco_line_covered": 0,
                "jacoco_line_missed": 0,
                "jacoco_branch_covered": 0,
                "jacoco_branch_missed": 0,
            })
            ms["jacoco_line_covered"] = lc
            ms["jacoco_line_missed"] = lm
            ms["jacoco_branch_covered"] = bc
            ms["jacoco_branch_missed"] = bm
        except Exception:
            continue

    modules_out = []
    failing_modules = []
    for mod in sorted(per_module.keys()):
        d = per_module[mod]
        m_ex = max(0, d["tests_total"] - d["tests_skipped"])
        m_pa = max(0, m_ex - d["tests_failures"] - d["tests_errors"])
        m_lt = d["jacoco_line_covered"] + d["jacoco_line_missed"]
        m_bt = d["jacoco_branch_covered"] + d["jacoco_branch_missed"]
        if d["tests_failures"] > 0 or d["tests_errors"] > 0:
            failing_modules.append(mod)
        modules_out.append({
            **d,
            "tests_executed": m_ex,
            "tests_passed": m_pa,
            "pass_rate_pct": round(m_pa / m_ex * 100.0, 2) if m_ex > 0 else None,
            "jacoco_line_total": m_lt,
            "line_coverage_pct": round(d["jacoco_line_covered"] / m_lt * 100.0, 2) if m_lt > 0 else None,
            "jacoco_branch_total": m_bt,
            "branch_coverage_pct": round(d["jacoco_branch_covered"] / m_bt * 100.0, 2) if m_bt > 0 else None,
        })

    line_total = line_cov + line_miss
    branch_total = branch_cov + branch_miss
    line_cov_pct = round(line_cov / line_total * 100.0, 2) if line_total > 0 else None
    branch_cov_pct = round(branch_cov / branch_total * 100.0, 2) if branch_total > 0 else None

    top_causes = [
        {"module": mod, "type": etype, "message": msg, "count": cnt}
        for (mod, etype, msg), cnt in cause_counter.most_common(12)
    ]

    result = {
        "tool": "maven-surefire / jacoco",
        "tag": tag,
        "metadata": metadata or {},
        "surefire_suites": suites,
        "modules_with_reports": [m["module"] for m in modules_out],
        "failing_modules": failing_modules,
        "tests_total": tests_total,
        "tests_executed": executed,
        "tests_passed": passed,
        "tests_failures": failures,
        "tests_errors": errors,
        "tests_skipped": skipped,
        "test_pass_rate_pct": pass_rate,
        "jacoco_reports_found": jacoco_found,
        "line_covered": line_cov,
        "line_missed": line_miss,
        "line_total": line_total,
        "line_coverage_pct": line_cov_pct,
        "branch_covered": branch_cov,
        "branch_missed": branch_miss,
        "branch_total": branch_total,
        "branch_coverage_pct": branch_cov_pct,
        "per_module": modules_out,
        "top_failure_causes": top_causes,
        "note": (
            f"Parsed directly from {suites} Surefire XML suites and {jacoco_found} JaCoCo XML reports. "
            + (f"Failing modules: {', '.join(failing_modules)}." if failing_modules else "All executed modules passed 100%.")
        ),
    }

    (raw_dir / f"maven_tests_{tag}.json").write_text(json.dumps(result, indent=2), encoding="utf-8")
    return result
