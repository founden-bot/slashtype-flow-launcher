#!/usr/bin/env python3
"""
Tests Slashtype for Flow Launcher using the exact `python -S` + `runpy.run_path`
invocation that Flow-Launcher/Flow.Launcher.PluginsManifest CI runs on Windows,
plus unit tests for filtering, placeholder expansion, local add, and cloud API sync.
"""
import http.server
import json
import os
import subprocess
import sys
import tempfile
import threading
import uuid
from pathlib import Path

DIR = Path(__file__).resolve().parent
MAIN = DIR / "main.py"
PLUGIN_JSON = json.loads((DIR / "plugin.json").read_text(encoding="utf-8"))


def run_flow_call(payload: dict, env: dict) -> dict:
    sys_path_setup = (
        f"import sys; "
        f"sys.path.append(r'{DIR}'); "
        f"import runpy; "
        f"runpy.run_path(r'{MAIN}', None, '__main__')"
    )
    proc = subprocess.run(
        [sys.executable, "-S", "-c", sys_path_setup, json.dumps(payload)],
        capture_output=True,
        text=True,
        env=env,
        timeout=15,
    )
    assert proc.returncode == 0, f"Non-zero exit {proc.returncode}: stderr={proc.stderr}"
    if proc.stdout.strip():
        return json.loads(proc.stdout)
    return {}


def main() -> None:
    # 1. Validate plugin.json fields & UUID v4
    parsed_uuid = uuid.UUID(PLUGIN_JSON["ID"], version=4)
    assert str(parsed_uuid) == PLUGIN_JSON["ID"]
    assert PLUGIN_JSON["Language"] == "python"
    assert PLUGIN_JSON["ExecuteFileName"] == "main.py"
    assert (DIR / "Images" / "app.png").exists()

    with tempfile.TemporaryDirectory() as tmp:
        env = dict(os.environ)
        env["APPDATA"] = tmp

        # 2. Exact Flow Launcher CI smoke test (`python -S`, empty query)
        res = run_flow_call({"method": "query", "parameters": [""], "Settings": json.dumps({"api_key": "", "api_base": "https://slashtype.co"})}, env)
        assert isinstance(res.get("result"), list) and len(res["result"]) >= 8, f"Expected starter snippets, got: {res}"

        # 3. Search filter test
        res2 = run_flow_call({"method": "query", "parameters": ["meet"], "Settings": "{}"}, env)
        titles = [r["Title"] for r in res2["result"]]
        assert any("/meeting" in t for t in titles), f"Expected /meeting in {titles}"

        # 4. Local add snippet & persist across runs
        run_flow_call({"method": "add_snippet", "parameters": ["/hello", "Hello world!"], "Settings": "{}"}, env)
        res3 = run_flow_call({"method": "query", "parameters": ["hello"], "Settings": "{}"}, env)
        assert any("/hello" in r["Title"] for r in res3["result"]), f"Saved local snippet missing: {res3}"

        # 5. Context menu test
        ctx = run_flow_call({"method": "context_menu", "parameters": [{"keyword": "/hello", "name": "hello", "text": "Hello {date}"}], "Settings": "{}"}, env)
        assert len(ctx.get("result", [])) >= 3

        # 6. Cloud API GET & POST test against local mock /api/v1/snippets
        posted = []

        class MockHandler(http.server.BaseHTTPRequestHandler):
            def log_message(self, *args):
                pass

            def do_GET(self):
                assert self.path == "/api/v1/snippets"
                assert self.headers.get("Authorization") == "Bearer sla_test_key"
                self.send_response(200)
                self.send_header("Content-Type", "application/json")
                self.end_headers()
                self.wfile.write(json.dumps({
                    "snippets": [{"keyword": "/cloudsig", "name": "Cloud Signature", "text": "Cheers,\nCloud"}]
                }).encode("utf-8"))

            def do_POST(self):
                assert self.path == "/api/v1/snippets"
                assert self.headers.get("Authorization") == "Bearer sla_test_key"
                length = int(self.headers.get("Content-Length", "0"))
                posted.append(json.loads(self.rfile.read(length).decode("utf-8")))
                self.send_response(201)
                self.send_header("Content-Type", "application/json")
                self.end_headers()
                self.wfile.write(b'{"ok":true}')

        server = http.server.HTTPServer(("127.0.0.1", 0), MockHandler)
        port = server.server_address[1]
        t = threading.Thread(target=server.serve_forever, daemon=True)
        t.start()
        try:
            cloud_settings = json.dumps({"api_key": "sla_test_key", "api_base": f"http://127.0.0.1:{port}"})
            res_cloud = run_flow_call({"method": "query", "parameters": ["cloudsig"], "Settings": cloud_settings}, env)
            assert any("/cloudsig" in r["Title"] for r in res_cloud["result"]), f"Cloud snippet not synced: {res_cloud}"

            run_flow_call({"method": "add_snippet", "parameters": ["/team", "Team reply"], "Settings": cloud_settings}, env)
            assert posted and posted[0] == {"keyword": "/team", "name": "team", "text": "Team reply"}, f"Bad POST body: {posted}"
        finally:
            server.shutdown()

    print("All Slashtype for Flow Launcher tests passed!")


if __name__ == "__main__":
    main()
