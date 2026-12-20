"""
Wrapper for `cloc` CLI tool (with pure-Python fallback if cloc is not installed).
Produces raw JSON output saved to data/raw/cloc_<tag>.json and normalized size metrics.
"""

from __future__ import annotations

import json
import shutil
import subprocess
from pathlib import Path
from typing import Dict, Any


EXCLUDE_DIRS = "target,.git,node_modules,pdfsam-docs,build,dist"


def _run_cloc_cli(repo_path: Path, subdir_regex: str | None = None) -> Dict[str, Any] | None:
    cloc_bin = shutil.which("cloc")
    if not cloc_bin:
        return None
    cmd = [
        cloc_bin,
        "--json",
        f"--exclude-dir={EXCLUDE_DIRS}",
    ]
    if subdir_regex:
        cmd.extend(["--fullpath", f"--match-f={subdir_regex}"])
    cmd.append(str(repo_path))
    try:
        res = subprocess.run(cmd, capture_output=True, text=True, timeout=120, check=True)
        return json.loads(res.stdout)
    except Exception:
        return None


def _python_count_java(repo_path: Path, main_only: bool = True) -> Dict[str, Any]:
    files = 0
    blank = 0
    comment = 0
    code = 0
    marker = "src/main/java" if main_only else "src/test/java"
    for p in repo_path.rglob("*.java"):
        posix = p.as_posix()
        if "/target/" in posix or "/.git/" in posix or "/pdfsam-docs/" in posix:
            continue
        if marker not in posix:
            continue
        files += 1
        in_block = False
        try:
            text = p.read_text(encoding="utf-8", errors="ignore")
        except Exception:
            continue
        for raw in text.splitlines():
            s = raw.strip()
            if not s:
                blank += 1
                continue
            if in_block:
                comment += 1
                if "*/" in s:
                    in_block = False
                continue
            if s.startswith("//"):
                comment += 1
            elif s.startswith("/*"):
                comment += 1
                if "*/" not in s:
                    in_block = True
            else:
                code += 1
    return {
        "Java": {"nFiles": files, "blank": blank, "comment": comment, "code": code},
        "SUM": {"nFiles": files, "blank": blank, "comment": comment, "code": code},
        "_tool": "python-fallback",
    }


def collect_cloc(repo_path: Path, tag: str, raw_dir: Path) -> Dict[str, Any]:
    raw_dir.mkdir(parents=True, exist_ok=True)

    full_res = _run_cloc_cli(repo_path)
    main_res = _run_cloc_cli(repo_path, r"src[\\/]main[\\/]java")
    test_res = _run_cloc_cli(repo_path, r"src[\\/]test[\\/]java")

    tool_used = "cloc"
    if main_res is None:
        main_res = _python_count_java(repo_path, main_only=True)
        tool_used = "python-fallback"
    if test_res is None:
        test_res = _python_count_java(repo_path, main_only=False)
    if full_res is None:
        full_res = {"Java": {
            "nFiles": main_res["Java"]["nFiles"] + test_res["Java"]["nFiles"],
            "blank": main_res["Java"]["blank"] + test_res["Java"]["blank"],
            "comment": main_res["Java"]["comment"] + test_res["Java"]["comment"],
            "code": main_res["Java"]["code"] + test_res["Java"]["code"],
        }, "_tool": "python-fallback"}

    raw_payload = {
        "tag": tag,
        "tool": tool_used,
        "full": full_res,
        "main_java": main_res,
        "test_java": test_res,
    }
    (raw_dir / f"cloc_{tag}.json").write_text(json.dumps(raw_payload, indent=2), encoding="utf-8")

    m = main_res.get("Java", {"nFiles": 0, "blank": 0, "comment": 0, "code": 0})
    t = test_res.get("Java", {"nFiles": 0, "blank": 0, "comment": 0, "code": 0})

    return {
        "tool": tool_used,
        "main_java_files": m["nFiles"],
        "main_sloc": m["code"],
        "main_comment": m["comment"],
        "main_blank": m["blank"],
        "main_total_lines": m["code"] + m["comment"] + m["blank"],
        "test_java_files": t["nFiles"],
        "test_sloc": t["code"],
        "total_java_files": m["nFiles"] + t["nFiles"],
        "total_java_sloc": m["code"] + t["code"],
    }
