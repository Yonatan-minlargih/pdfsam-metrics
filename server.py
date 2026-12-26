"""
Lightweight local HTTP server for the SEng5053 Software Metrics Aggregator Dashboard.
No Docker or external web framework required (pure Python stdlib).

Usage:
    python server.py --repo ../pdfsam --port 8080
"""

from __future__ import annotations

import argparse
import json
import mimetypes
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlparse

from collector.aggregate import run_aggregation

ROOT = Path(__file__).resolve().parent
DASHBOARD_DIR = ROOT / "dashboard"
DATA_DIR = ROOT / "data"

REPO_PATH: Path = (ROOT / "../pdfsam").resolve()
V1_TAG = "v5.4.5"
V2_TAG = "v6.0.0"


class MetricsHandler(SimpleHTTPRequestHandler):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, directory=str(DASHBOARD_DIR), **kwargs)

    def end_headers(self):
        self.send_header("Cache-Control", "no-store, no-cache, must-revalidate")
        self.send_header("Pragma", "no-cache")
        super().end_headers()

    def _send_json(self, code: int, payload: dict):
        body = json.dumps(payload).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        parsed = urlparse(self.path)
        if parsed.path == "/api/metrics":
            mpath = DATA_DIR / "aggregated_metrics.json"
            if not mpath.exists():
                self._send_json(404, {"error": "No metrics data yet. Click 'Run Analysis' or execute collector/aggregate.py."})
                return
            body = mpath.read_bytes()
            self.send_response(200)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
            return

        if parsed.path == "/api/raw-list":
            raw_dir = DATA_DIR / "raw"
            files = []
            if raw_dir.exists():
                for p in sorted(raw_dir.glob("*.json")):
                    files.append({"name": p.name, "size_kb": round(p.stat().st_size / 1024, 1)})
            self._send_json(200, {"files": files})
            return

        if parsed.path.startswith("/api/raw/"):
            fname = parsed.path[len("/api/raw/"):]
            # Strict basename guard against path traversal
            if "/" in fname or "\\" in fname or ".." in fname or not fname.endswith(".json"):
                self._send_json(400, {"error": "Invalid raw file name."})
                return
            rpath = (DATA_DIR / "raw" / fname).resolve()
            if not rpath.exists() or rpath.parent != (DATA_DIR / "raw").resolve():
                self._send_json(404, {"error": "Raw tool output not found."})
                return
            body = rpath.read_bytes()
            # Cap inline preview to 120 KB so huge raw JSON files remain snappy
            if len(body) > 120_000:
                snippet = body[:120_000].decode("utf-8", errors="ignore")
                self._send_json(200, {"name": fname, "truncated": True, "size_bytes": len(body), "preview": snippet})
                return
            self._send_json(200, {"name": fname, "truncated": False, "size_bytes": len(body), "preview": body.decode("utf-8", errors="ignore")})
            return

        if parsed.path == "/api/export/csv":
            cpath = DATA_DIR / "metrics_summary.csv"
            if not cpath.exists():
                self._send_json(404, {"error": "CSV export not generated yet."})
                return
            body = cpath.read_bytes()
            self.send_response(200)
            self.send_header("Content-Type", "text/csv; charset=utf-8")
            self.send_header("Content-Disposition", 'attachment; filename="pdfsam_metrics_summary.csv"')
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
            return

        return super().do_GET()

    def do_POST(self):
        parsed = urlparse(self.path)
        if parsed.path == "/api/run":
            if not REPO_PATH.exists():
                self._send_json(400, {"error": f"Repository path not found: {REPO_PATH}"})
                return
            try:
                payload = run_aggregation(REPO_PATH, V1_TAG, V2_TAG)
                self._send_json(200, {"status": "ok", "generated_at": payload["generated_at"], "metrics_count": len(payload["metrics"])})
            except Exception as exc:
                self._send_json(500, {"error": str(exc)})
            return
        self._send_json(404, {"error": "Endpoint not found"})


def main():
    global REPO_PATH, V1_TAG, V2_TAG
    parser = argparse.ArgumentParser(description="Start SEng5053 Metrics Dashboard server.")
    parser.add_argument("--repo", default="../pdfsam", help="Path to local pdfsam git repository")
    parser.add_argument("--v1", default="v5.4.5", help="Baseline release tag")
    parser.add_argument("--v2", default="v6.0.0", help="Target release tag")
    parser.add_argument("--port", type=int, default=8080, help="HTTP port")
    args = parser.parse_args()

    REPO_PATH = Path(args.repo).resolve()
    V1_TAG = args.v1
    V2_TAG = args.v2

    server = ThreadingHTTPServer(("127.0.0.1", args.port), MetricsHandler)
    print(f"SEng5053 Metrics Dashboard running at http://127.0.0.1:{args.port}")
    print(f"Target repository: {REPO_PATH} ({V1_TAG} vs {V2_TAG})")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nShutting down.")


if __name__ == "__main__":
    main()
