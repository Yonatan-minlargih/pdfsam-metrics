"""
Real AST-based Java metrics wrapper using JavaParser 3.26.4 (`AstAnalyzer.java`)
plus auditable IFPUG Function Point analysis (`config/function_points_spec.json`).

Computes:
- Size & Complexity: Cyclomatic Complexity (CC), full whole-program Halstead Software Science
  (Ch. 5 Slides 18-36, B = E^(2/3)/3000, T = E/18), Maintainability Index (both VS normalized
  0-100 and classic Oman-Hagemeister with comment ratio, using avg method CC), and IFPUG
  user-view Function Points (Ch. 5 Slides 60-94 + Slide 86 ISBSG cross-check).
- Object-Oriented (CK) metrics: WMC, DIT (with JDK/JavaFX depths), NOC, CBO (internal + total),
  RFC (name/arity incl. constructors), and LCOM* (instance fields only, shadowing-aware).
- Code Duplication: Normalized 8-line clone detector reporting BOTH total-SLOC % (SonarQube-
  comparable denominator) and comparable-line %.

Saves raw class-level data to data/raw/java_metrics_<tag>.json.
"""

from __future__ import annotations

import json
import subprocess
from pathlib import Path
from typing import Dict, Any

ROOT = Path(__file__).resolve().parent.parent
FP_SPEC_PATH = ROOT / "config" / "function_points_spec.json"
AST_ANALYZER_JAVA = Path(__file__).resolve().parent / "AstAnalyzer.java"


def _find_javaparser_jar() -> Path:
    candidates = [
        ROOT / "tools" / "javaparser-core-3.26.4.jar",
        Path.home() / ".m2" / "repository" / "com" / "github" / "javaparser" / "javaparser-core" / "3.26.4" / "javaparser-core-3.26.4.jar",
    ]
    for c in candidates:
        if c.exists():
            return c
    # Search any installed javaparser-core version in local .m2
    m2_dir = Path.home() / ".m2" / "repository" / "com" / "github" / "javaparser" / "javaparser-core"
    if m2_dir.exists():
        jars = sorted(m2_dir.rglob("javaparser-core-*.jar"), reverse=True)
        jars = [j for j in jars if not j.name.endswith(("-sources.jar", "-javadoc.jar"))]
        if jars:
            return jars[0]
    raise FileNotFoundError(
        "javaparser-core JAR not found. Run: mvn -q -B dependency:get \"-Dartifact=com.github.javaparser:javaparser-core:3.26.4\""
    )


def compute_function_points(tag: str) -> Dict[str, Any]:
    """Compute IFPUG 4.x Function Points from audited user-view specification."""
    spec = json.loads(FP_SPEC_PATH.read_text(encoding="utf-8"))
    ver_key = "v5_4_5" if "5.4.5" in tag else "v6_0_0"
    weights = spec["weights"]

    counts = {"ILF": 0, "EIF": 0, "EI": 0, "EO": 0, "EQ": 0}
    weighted = {"ILF": 0, "EIF": 0, "EI": 0, "EO": 0, "EQ": 0}
    items_included = []

    for comp in spec["components"]:
        if not comp.get(ver_key, True):
            continue
        ctype = comp["type"]
        cx = comp["complexity"]
        w = weights[ctype][cx]
        counts[ctype] += 1
        weighted[ctype] += w
        items_included.append({
            "type": ctype,
            "name": comp["name"],
            "complexity": cx,
            "weight": w,
            "evidence": comp["evidence"],
        })

    ufp = sum(weighted.values())
    gsc_rows = []
    gsc_sum = 0
    for g in spec["gsc_factors"]:
        val = int(g[ver_key])
        gsc_sum += val
        gsc_rows.append({
            "id": g["id"],
            "name": g["name"],
            "rating": val,
            "rationale": g["rationale"],
        })

    # Ch. 5 Slide 76: TCF = 0.65 + 0.01 * Sum(F_i), i=1..14
    # Note: 14 * 3 = 42 -> TCF = 1.07 (NOT 1.00!)
    tcf = round(0.65 + 0.01 * gsc_sum, 4)
    afp = round(ufp * tcf, 2)

    # Ch. 5 Slide 86: ISBSG Java average = 10.6 hours/FP
    isbsg = spec["isbsg_benchmark"]
    isbsg_hours = round(afp * isbsg["java_hours_per_fp"], 1)
    isbsg_pm = round(isbsg_hours / isbsg["hours_per_person_month"], 2)

    return {
        "method": "IFPUG 4.x User-View Specification (Ch. 5 Slides 60-94)",
        "ilf": counts["ILF"],
        "eif": counts["EIF"],
        "ei": counts["EI"],
        "eo": counts["EO"],
        "eq": counts["EQ"],
        "weighted": weighted,
        "ufp": ufp,
        "gsc_sum": gsc_sum,
        "vaf": tcf,
        "tcf": tcf,
        "afp": afp,
        "isbsg_java_hours_per_fp": isbsg["java_hours_per_fp"],
        "isbsg_implied_hours": isbsg_hours,
        "isbsg_implied_pm": isbsg_pm,
        "gsc_factors": gsc_rows,
        "components": items_included,
        "note": (
            f"IFPUG 4.x user-view count (ILF={counts['ILF']}, EIF={counts['EIF']}, EI={counts['EI']}, EO={counts['EO']}, EQ={counts['EQ']}; "
            f"UFP={ufp}, ΣGSC={gsc_sum}, TCF=0.65+0.01×{gsc_sum}={tcf:.2f}, AFP={afp}). "
            f"ISBSG check (Ch. 5 Slide 86, 10.6 h/FP): {isbsg_hours:,.1f} h ≈ {isbsg_pm} PM (vs rejected regex heuristic 2,958 FP ≈ 196 PM)."
        ),
    }


def collect_java_metrics(repo_path: Path, tag: str, raw_dir: Path) -> Dict[str, Any]:
    raw_dir.mkdir(parents=True, exist_ok=True)
    jar_path = _find_javaparser_jar()
    out_path = raw_dir / f"java_metrics_{tag}.json"

    cmd = ["java", "-cp", str(jar_path), str(AST_ANALYZER_JAVA), str(repo_path), str(out_path)]
    res = subprocess.run(cmd, capture_output=True, text=True, timeout=180)
    if res.returncode != 0:
        raise RuntimeError(f"AstAnalyzer failed for {tag}:\nSTDOUT: {res.stdout}\nSTDERR: {res.stderr}")

    payload = json.loads(out_path.read_text(encoding="utf-8"))
    summary = payload["summary"]
    summary["tag"] = tag

    # Attach audited IFPUG Function Points (Ch. 5 Slides 60-94)
    fp = compute_function_points(tag)
    summary["complexity"]["function_points"] = fp

    out_path.write_text(json.dumps(payload, indent=2), encoding="utf-8")
    return summary
