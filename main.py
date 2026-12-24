# -*- coding: utf-8 -*-
"""
Slashtype plugin for Flow Launcher (https://slashtype.co/flow-launcher).
Pure Python standard library (zero external dependencies, compatible with `python -S`).
"""

import ctypes
import datetime
import json
import os
import re
import subprocess
import sys
import urllib.error
import urllib.request
import webbrowser
from pathlib import Path

DEFAULT_API_BASE = "https://slashtype.co"
FREE_LOCAL_LIMIT = 20
ICON_PATH = "Images/app.png"
CACHE_TTL_SECONDS = 300

STARTER_SNIPPETS = [
    {
        "keyword": "/meeting",
        "name": "Meeting notes",
        "text": "Meeting — {date}\n- Attendees: \n- Agenda:\n  - \n- Action items:\n  - ",
    },
    {
        "keyword": "/followup",
        "name": "Quick follow-up",
        "text": "Hi,\n\nFollowing up on my earlier note from {date}. Let me know what works best on your side.\n\nBest,",
    },
    {
        "keyword": "/standup",
        "name": "Daily standup",
        "text": "Yesterday:\n- \nToday:\n- \nBlockers:\n- None",
    },
    {
        "keyword": "/thanks",
        "name": "Thank you reply",
        "text": "Thanks for reaching out — I'll review this and get back to you shortly.",
    },
    {
        "keyword": "/intro",
        "name": "Quick introduction",
        "text": "Great to connect! Happy to share details or hop on a quick call this week.",
    },
    {
        "keyword": "/bug",
        "name": "Bug report",
        "text": "Issue ({date} {time}):\nSteps to reproduce:\n1. \nExpected:\nActual:",
    },
    {
        "keyword": "/date",
        "name": "Today's ISO date",
        "text": "{date}",
    },
    {
        "keyword": "/now",
        "name": "Current timestamp",
        "text": "{datetime}",
    },
]


def data_dir() -> Path:
    appdata = os.environ.get("APPDATA")
    if appdata:
        base = Path(appdata) / "FlowLauncher" / "Settings" / "Plugins" / "Slashtype"
    else:
        base = Path.home() / ".slashtype" / "flow-launcher"
    try:
        base.mkdir(parents=True, exist_ok=True)
    except OSError:
        base = Path(os.path.dirname(os.path.abspath(__file__)))
    return base


def state_file() -> Path:
    return data_dir() / "library-cache.json"


def normalize_keyword(raw: str) -> str:
    cleaned = re.sub(r"\s+", "", str(raw or "").strip())
    if not cleaned:
        return ""
    return cleaned if cleaned.startswith("/") else "/" + cleaned


def normalize_snippet(item) -> dict | None:
    if not isinstance(item, dict):
        return None
    kw = normalize_keyword(item.get("keyword", ""))
    text = item.get("text")
    if not isinstance(text, str):
        text = item.get("body", "")
    if not kw or len(kw) < 2 or not isinstance(text, str) or not text:
        return None
    name = item.get("name") or item.get("title") or kw[1:]
    name = str(name).strip() or kw[1:]
    return {"keyword": kw, "name": name, "text": text}


def dedupe_snippets(items) -> list:
    by_key = {}
    for raw in items or []:
        norm = normalize_snippet(raw)
        if norm:
            by_key[norm["keyword"].lower()] = norm
    return sorted(by_key.values(), key=lambda x: x["keyword"].lower())


def normalize_api_base(raw: str) -> str:
    base = str(raw or DEFAULT_API_BASE).strip().rstrip("/")
    if not re.match(r"^https?://", base, re.I):
        return DEFAULT_API_BASE
    return base


def load_state() -> dict:
    p = state_file()
    default_state = {
        "local_snippets": list(STARTER_SNIPPETS),
        "cloud_snippets": [],
        "last_sync": 0,
    }
    if not p.exists():
        return default_state
    try:
        saved = json.loads(p.read_text(encoding="utf-8"))
        if isinstance(saved, dict):
            local = dedupe_snippets(saved.get("local_snippets") or STARTER_SNIPPETS)
            cloud = dedupe_snippets(saved.get("cloud_snippets") or [])
            return {
                "local_snippets": local or list(STARTER_SNIPPETS),
                "cloud_snippets": cloud,
                "last_sync": float(saved.get("last_sync") or 0),
            }
    except Exception:
        pass
    return default_state


def save_state(state: dict) -> None:
    try:
        state_file().write_text(json.dumps(state, indent=2, ensure_ascii=False), encoding="utf-8")
    except OSError:
        pass


def read_clipboard() -> str:
    if sys.platform == "win32":
        try:
            CF_UNICODETEXT = 13
            user32 = ctypes.windll.user32
            kernel32 = ctypes.windll.kernel32
            if not user32.OpenClipboard(0):
                return ""
            try:
                handle = user32.GetClipboardData(CF_UNICODETEXT)
                if not handle:
                    return ""
                ptr = kernel32.GlobalLock(handle)
                if not ptr:
                    return ""
                try:
                    return ctypes.wstring_at(ptr)
                finally:
                    kernel32.GlobalUnlock(handle)
            finally:
                user32.CloseClipboard()
        except Exception:
            return ""
    if sys.platform == "darwin":
        try:
            return subprocess.check_output(["pbpaste"], text=True, timeout=2)
        except Exception:
            return ""
    return ""


def write_clipboard(text: str) -> bool:
    if sys.platform == "win32":
        try:
            CF_UNICODETEXT = 13
            GMEM_MOVEABLE = 0x0002
            user32 = ctypes.windll.user32
            kernel32 = ctypes.windll.kernel32
            encoded = (text + "\0").encode("utf-16-le")
            h_mem = kernel32.GlobalAlloc(GMEM_MOVEABLE, len(encoded))
            if not h_mem:
                raise RuntimeError("GlobalAlloc failed")
            ptr = kernel32.GlobalLock(h_mem)
            if not ptr:
                kernel32.GlobalFree(h_mem)
                raise RuntimeError("GlobalLock failed")
            ctypes.memmove(ptr, encoded, len(encoded))
            kernel32.GlobalUnlock(h_mem)
            if not user32.OpenClipboard(0):
                kernel32.GlobalFree(h_mem)
                raise RuntimeError("OpenClipboard failed")
            try:
                user32.EmptyClipboard()
                user32.SetClipboardData(CF_UNICODETEXT, h_mem)
            finally:
                user32.CloseClipboard()
            return True
        except Exception:
            try:
                subprocess.run(["clip"], input=text.encode("utf-16-le"), check=True, timeout=3)
                return True
            except Exception:
                return False
    if sys.platform == "darwin":
        try:
            subprocess.run(["pbcopy"], input=text, text=True, check=True, timeout=3)
            return True
        except Exception:
            return False
    return False


def expand_placeholders(template: str, now: datetime.datetime | None = None, clipboard: str | None = None) -> str:
    dt = now or datetime.datetime.now()
    date_str = dt.strftime("%Y-%m-%d")
    time_str = dt.strftime("%H:%M")
    datetime_str = f"{date_str} {time_str}"
    out = str(template or "")
    out = re.sub(r"\{datetime\}", lambda _: datetime_str, out, flags=re.I)
    out = re.sub(r"\{date\}", lambda _: date_str, out, flags=re.I)
    out = re.sub(r"\{time\}", lambda _: time_str, out, flags=re.I)
    if re.search(r"\{clipboard\}", out, flags=re.I):
        clip_val = clipboard if clipboard is not None else read_clipboard()
        out = re.sub(r"\{clipboard\}", lambda _: clip_val, out, flags=re.I)
    return out


def fetch_cloud_snippets(api_base: str, api_key: str, timeout: int = 8) -> list:
    url = f"{normalize_api_base(api_base)}/api/v1/snippets"
    req = urllib.request.Request(
        url,
        method="GET",
        headers={
            "Authorization": f"Bearer {api_key.strip()}",
            "Accept": "application/json",
            "User-Agent": "Slashtype-FlowLauncher/1.0.0",
        },
    )
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        payload = json.loads(resp.read().decode("utf-8"))
    rows = payload if isinstance(payload, list) else payload.get("snippets", [])
    return dedupe_snippets(rows)


def add_cloud_snippet(api_base: str, api_key: str, snippet: dict, timeout: int = 8) -> dict:
    norm = normalize_snippet(snippet)
    if not norm:
        raise ValueError("Provide a /keyword and snippet text")
    url = f"{normalize_api_base(api_base)}/api/v1/snippets"
    body = json.dumps({
        "keyword": norm["keyword"],
        "name": norm["name"],
        "text": norm["text"],
    }).encode("utf-8")
    req = urllib.request.Request(
        url,
        data=body,
        method="POST",
        headers={
            "Authorization": f"Bearer {api_key.strip()}",
            "Content-Type": "application/json",
            "Accept": "application/json",
            "User-Agent": "Slashtype-FlowLauncher/1.0.0",
        },
    )
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        resp.read()
    return norm


def parse_settings(raw_settings) -> dict:
    if isinstance(raw_settings, dict):
        return raw_settings
    if isinstance(raw_settings, str) and raw_settings.strip():
        try:
            parsed = json.loads(raw_settings)
            if isinstance(parsed, dict):
                return parsed
        except Exception:
            pass
    return {}


def preview_line(text: str, max_len: int = 90) -> str:
    one = re.sub(r"\s+", " ", str(text or "")).strip()
    return one if len(one) <= max_len else one[: max_len - 1] + "…"


class SlashtypeFlowPlugin:
    def __init__(self, settings: dict):
        self.settings = settings or {}
        self.api_key = str(self.settings.get("api_key") or "").strip()
        self.api_base = normalize_api_base(self.settings.get("api_base") or DEFAULT_API_BASE)
        self.state = load_state()

    def active_snippets(self) -> list:
        if self.api_key:
            now_ts = datetime.datetime.now().timestamp()
            if not self.state["cloud_snippets"] or (now_ts - self.state["last_sync"]) > CACHE_TTL_SECONDS:
                try:
                    self.state["cloud_snippets"] = fetch_cloud_snippets(self.api_base, self.api_key, timeout=4)
                    self.state["last_sync"] = now_ts
                    save_state(self.state)
                except Exception:
                    pass
            if self.state["cloud_snippets"]:
                return dedupe_snippets(self.state["local_snippets"] + self.state["cloud_snippets"])
        return dedupe_snippets(self.state["local_snippets"])

    def query(self, raw_query: str) -> list:
        q = str(raw_query or "").strip()
        lower = q.lower()

        # Quick command: `st add /keyword Snippet text`
        if lower == "add" or lower.startswith("add "):
            rest = q[3:].strip()
            parts = rest.split(None, 1)
            if len(parts) == 2:
                kw = normalize_keyword(parts[0])
                text = parts[1].strip()
                target = "your Slashtype cloud library" if self.api_key else "local offline snippets"
                return [
                    {
                        "Title": f"Save {kw}",
                        "SubTitle": f"Add to {target}: {preview_line(text, 70)}",
                        "IcoPath": ICON_PATH,
                        "JsonRPCAction": {
                            "method": "add_snippet",
                            "parameters": [kw, text],
                            "dontHideAfterAction": False,
                        },
                    }
                ]
            return [
                {
                    "Title": "Add a snippet: st add /keyword Your snippet text",
                    "SubTitle": "Example: st add /sig Best regards, Alex",
                    "IcoPath": ICON_PATH,
                }
            ]

        # Quick command: `st sync`
        if lower == "sync":
            if not self.api_key:
                return [
                    {
                        "Title": "Connect your Slashtype library to sync",
                        "SubTitle": "Opens slashtype.co/app/keys?app=flowlauncher — paste the key in Plugin Settings",
                        "IcoPath": ICON_PATH,
                        "JsonRPCAction": {
                            "method": "open_url",
                            "parameters": [f"{self.api_base}/app/keys?app=flowlauncher"],
                        },
                    }
                ]
            return [
                {
                    "Title": "Sync Slashtype cloud library now",
                    "SubTitle": f"Fetch latest snippets from {self.api_base}/api/v1/snippets",
                    "IcoPath": ICON_PATH,
                    "JsonRPCAction": {
                        "method": "sync_library",
                        "parameters": [],
                    },
                }
            ]

        # Quick command: `st connect`
        if lower == "connect":
            return [
                {
                    "Title": "Connect Slashtype account (open Apps & keys)",
                    "SubTitle": "Create a scoped read-and-add key and paste it in Flow Launcher → Settings → Plugins → Slashtype",
                    "IcoPath": ICON_PATH,
                    "JsonRPCAction": {
                        "method": "open_url",
                        "parameters": [f"{self.api_base}/app/keys?app=flowlauncher"],
                    },
                }
            ]

        snippets = self.active_snippets()
        bare = lower[1:] if lower.startswith("/") else lower
        if lower:
            matches = [
                s for s in snippets
                if lower in s["keyword"].lower()
                or bare in s["keyword"][1:].lower()
                or lower in s["name"].lower()
                or lower in s["text"].lower()
            ]
        else:
            matches = snippets

        results = []
        for s in matches[:25]:
            results.append({
                "Title": f"{s['keyword']}  —  {s['name']}",
                "SubTitle": preview_line(s["text"]),
                "IcoPath": ICON_PATH,
                "ContextData": s,
                "JsonRPCAction": {
                    "method": "copy_snippet",
                    "parameters": [s["keyword"], s["text"]],
                    "dontHideAfterAction": False,
                },
            })

        if not q:
            results.append({
                "Title": "st add /keyword Text — Save a new snippet",
                "SubTitle": "Tip: type 'st connect' to sync across Windows, Mac, browsers, and editors",
                "IcoPath": ICON_PATH,
                "JsonRPCAction": {
                    "method": "open_url",
                    "parameters": [f"{self.api_base}/app/keys?app=flowlauncher"],
                },
            })
        elif not results:
            kw_hint = normalize_keyword(q.split()[0])
            results.append({
                "Title": f"No snippet matching '{q}'",
                "SubTitle": f"Type 'st add {kw_hint} Your text' to create one, or press Enter to open Slashtype",
                "IcoPath": ICON_PATH,
                "JsonRPCAction": {
                    "method": "open_url",
                    "parameters": [f"{self.api_base}/app"],
                },
            })

        return results

    def context_menu(self, data) -> list:
        snippet = data if isinstance(data, dict) else {}
        kw = snippet.get("keyword", "")
        text = snippet.get("text", "")
        items = []
        if text:
            items.append({
                "Title": f"Copy expanded {kw}",
                "SubTitle": "Resolves {date}, {time}, {datetime}, and {clipboard}",
                "IcoPath": ICON_PATH,
                "JsonRPCAction": {
                    "method": "copy_snippet",
                    "parameters": [kw, text],
                },
            })
            items.append({
                "Title": f"Copy raw template for {kw}",
                "SubTitle": preview_line(text, 70),
                "IcoPath": ICON_PATH,
                "JsonRPCAction": {
                    "method": "copy_raw",
                    "parameters": [text],
                },
            })
        items.append({
            "Title": "Sync Slashtype library",
            "SubTitle": f"Refresh snippets from {self.api_base}",
            "IcoPath": ICON_PATH,
            "JsonRPCAction": {
                "method": "sync_library",
                "parameters": [],
            },
        })
        items.append({
            "Title": "Open Slashtype web library",
            "SubTitle": f"{self.api_base}/app",
            "IcoPath": ICON_PATH,
            "JsonRPCAction": {
                "method": "open_url",
                "parameters": [f"{self.api_base}/app"],
            },
        })
        return items

    def copy_snippet(self, keyword: str, template: str) -> None:
        expanded = expand_placeholders(template)
        write_clipboard(expanded)

    def copy_raw(self, text: str) -> None:
        write_clipboard(str(text or ""))

    def add_snippet(self, keyword: str, text: str) -> None:
        norm = normalize_snippet({"keyword": keyword, "name": keyword.lstrip("/"), "text": text})
        if not norm:
            return
        if self.api_key:
            try:
                add_cloud_snippet(self.api_base, self.api_key, norm)
                self.state["cloud_snippets"] = dedupe_snippets(self.state["cloud_snippets"] + [norm])
                self.state["last_sync"] = datetime.datetime.now().timestamp()
                save_state(self.state)
                return
            except Exception:
                pass
        existing = [s for s in self.state["local_snippets"] if s["keyword"].lower() != norm["keyword"].lower()]
        if len(existing) < FREE_LOCAL_LIMIT:
            self.state["local_snippets"] = dedupe_snippets(existing + [norm])
            save_state(self.state)

    def sync_library(self) -> None:
        if not self.api_key:
            return
        try:
            self.state["cloud_snippets"] = fetch_cloud_snippets(self.api_base, self.api_key, timeout=8)
            self.state["last_sync"] = datetime.datetime.now().timestamp()
            save_state(self.state)
        except Exception:
            pass

    def open_url(self, url: str) -> None:
        if isinstance(url, str) and re.match(r"^https?://", url, re.I):
            webbrowser.open(url)


def dispatch(request_json: str) -> dict | None:
    req = json.loads(request_json)
    method = req.get("method", "query")
    params = req.get("parameters", [])
    settings = parse_settings(req.get("Settings"))
    plugin = SlashtypeFlowPlugin(settings)

    if method == "query":
        q = params[0] if params else ""
        return {"result": plugin.query(q)}
    if method == "context_menu":
        data = params[0] if params else {}
        return {"result": plugin.context_menu(data)}
    fn = getattr(plugin, method, None)
    if callable(fn):
        fn(*params)
    return None


def main() -> None:
    if len(sys.argv) < 2:
        print(json.dumps({"result": []}))
        return
    out = dispatch(sys.argv[1])
    if out is not None:
        print(json.dumps(out, ensure_ascii=False))


if __name__ == "__main__":
    main()
