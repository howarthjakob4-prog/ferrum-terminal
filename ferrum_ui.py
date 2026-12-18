#!/usr/bin/env python3
"""
FERRUM TERMINAL v0.5 -- USAGE + WORKSPACE TRUST + OWNER POLICY
Roles (Ferrum, 2026-12-16): Director: boss/shutdown/final verdict; Owner: their computer, on/off say (owner switch, default OFF),
team collaborator; The operator runs weighted models contained, audit, kill switch. Weights never loose/copied off server.
Ferrum's clean-room AI dev terminal. Original Ferrum code, layout, art.
Inspired only by the general concept of an agent-manager sidebar
(Inbox / Workspaces / Playground / Knowledge / Settings) -- no code,
assets, or UI copied from Google Antigravity or any other product.

Single file, Python standard library only. No pip installs needed.
Runs on the owner's Windows computer with:  py ferrum_ui.py
That starts a tiny local web server on 127.0.0.1 (this computer only,
never the network) and opens the Ferrum window in the browser.
Use --no-open to skip opening the browser, --port N to change port.

Permission rules are UNCHANGED from v0.1 (Ferrum, 2026-12-16 --
the owner's computer, the owner's permission):
- DEFAULT DENY: no file access outside an approved workspace folder.
- Approving a folder needs an explicit typed "yes" in the UI.
- Browser profiles/history/cookies, AppData, .ssh, and credential /
  token / password files are ALWAYS blocked.
- No browser-data access, no shell execution, no coding/changing
  project files. Confirm-before-change is the rule for any future v1.
- No network except optional localhost Ollama (127.0.0.1:11434).
  This UI server binds 127.0.0.1 only -- never 0.0.0.0.
- Only writes: ferrum_inbox.json, ferrum_permissions.json,
  ferrum_audit.log beside this script. Audit = time, action,
  allowed/denied, path. Never contents, never secrets.
- No API keys in code, ever.
- v0.3 voice: browser Web Speech API only. Voice input fills the
  composer; voice output (speechSynthesis) speaks Ferrum replies
  when the speaker toggle is ON. Ferrum code sends no audio
  anywhere; the browser/OS speech service may process microphone
  audio for recognition and provides the speaking voices.
- v0.3 tools (Blender / Roblox Studio / Unreal Engine 5): panels
  only. Connect records a task/plan -- it never launches apps.
- v0.3 hands (mouse control): OFF by default, owner typed "yes"
  enables for this session only (server memory, resets on
  restart), big STOP disables instantly, every action audit
  logged. Only action is a +40px test wiggle and back on Windows;
  no clicks, no typing.
"""

import argparse
import json
import os
import re
import sys
import threading
import time
import urllib.error
import urllib.request
import webbrowser
from datetime import datetime, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

SCRIPT_DIR = Path(__file__).resolve().parent
INBOX_FILE = SCRIPT_DIR / "ferrum_inbox.json"
PERMISSIONS_FILE = SCRIPT_DIR / "ferrum_permissions.json"
POLICY_FILE = SCRIPT_DIR / "ferrum_policy.json"
# Session usage counters (memory only; reset on restart).
USAGE = {"messages": 0, "chars_in": 0, "chars_out": 0,
         "started_at": None}

def load_policy():
    """Owner policy file, fail-closed.

    Absent file = defaults. Present but malformed = error string;
    callers then deny NEW workspace approvals and Hands until the
    owner fixes the file. Never guess at a broken policy.
    Format: {"denied_path_patterns": ["*\\private\\*"],
             "denied_commands": ["/read", "hands-wiggle"],
             "hands_allowed": true}
    """
    defaults = {"denied_path_patterns": [], "denied_commands": [],
                "hands_allowed": True}
    if not POLICY_FILE.exists():
        return defaults, None
    try:
        data = json.loads(POLICY_FILE.read_text(encoding="utf-8"))
    except Exception as exc:
        return defaults, f"ferrum_policy.json is not valid JSON ({exc})"
    if not isinstance(data, dict):
        return defaults, "ferrum_policy.json must be a JSON object"
    for key in ("denied_path_patterns", "denied_commands"):
        val = data.get(key, [])
        if not isinstance(val, list) or not all(
                isinstance(v, str) for v in val):
            return defaults, f"ferrum_policy.json: {key} must be a list of text"
        defaults[key] = val
    if "hands_allowed" in data:
        if not isinstance(data["hands_allowed"], bool):
            return defaults, "ferrum_policy.json: hands_allowed must be true or false"
        defaults["hands_allowed"] = data["hands_allowed"]
    return defaults, None

def policy_deny_reason(command, path=None):
    """Pre-tool deny hook. Returns plain reason, or None if allowed.

    Checked BEFORE read / workspace approval / hands actions.
    A malformed policy denies new approvals and hands (fail-closed);
    denied path patterns and denied commands always deny.
    """
    import fnmatch
    policy, error = load_policy()
    cmd = (command or "").strip().lower()
    if error and cmd in ("/workspace", "workspace", "hands-enable",
                         "hands-wiggle", "/hands"):
        return (f"Owner policy file is broken, so this is denied "
                f"until it is fixed: {error}. Nothing was touched.")
    if cmd in [c.strip().lower() for c in policy["denied_commands"]]:
        return f"Denied by owner policy: command {cmd} is on the deny list."
    if path is not None:
        text = str(path)
        for pat in policy["denied_path_patterns"]:
            if fnmatch.fnmatch(text.lower(), pat.lower()) or \
               fnmatch.fnmatch(Path(text).name.lower(), pat.lower()):
                return ("Denied by owner policy: that path matches "
                        "a denied pattern in ferrum_policy.json.")
    if cmd in ("hands-enable", "hands-wiggle") and not policy["hands_allowed"]:
        return "Denied by owner policy: hands_allowed is false."
    return None

def usage_text():
    """Session usage estimate. Honest: no paid model = 0 billed."""
    import math
    total_chars = USAGE["chars_in"] + USAGE["chars_out"]
    est = math.ceil(total_chars / 4) if total_chars else 0
    return "\n".join([
        "FERRUM USAGE -- this session only",
        f"Messages: {USAGE['messages']}",
        f"Characters in: {USAGE['chars_in']}  out: {USAGE['chars_out']}",
        f"Estimated tokens: ~{est} (rough chars/4 estimate, not a bill)",
        "Billed: 0 -- no paid model is connected; local/offline "
        "replies cost nothing.",
        "Quota: none set in Ferrum Terminal. Counters reset when "
        "the terminal restarts; there is no daily reset time.",
        f"Session started: {USAGE['started_at'] or 'just now'}",
    ])

def trust_scope_text(folder):
    return (f"Scope: ONLY {folder} and files directly inside it. "
            "This grant never widens: the parent folder, sibling "
            "folders, and subfolders are NOT approved by this yes. "
            "Each needs its own owner yes.")

AUDIT_FILE = SCRIPT_DIR / "ferrum_audit.log"
OLLAMA_URL = "http://127.0.0.1:11434"
MODEL = os.environ.get("FERRUM_MODEL", "llama3.2")
DEFAULT_PORT = 8765

# v0.3 hands: session permission lives in server memory ONLY.
# It resets every restart and is never saved to disk.
HANDS = {"enabled": False}
# v0.4 owner switch: the owner's on/off say. Default OFF; ON needs
# typed yes, OFF is instant and also disables Hands. Session only.
OWNER = {"on": False}
# Pending /apex shutdown confirmation from the composer (session only).
APEX_PENDING = {"shutdown": False}
HANDS_LOCK = threading.Lock()

TOOLS = {
    "blender": "Blender",
    "roblox": "Roblox Studio",
    "ue5": "Unreal Engine 5",
}

# Paths that are always blocked, approved workspace or not. (Same list
# as ferrum_terminal.py v0.1 -- keep the two in step.)
SENSITIVE_PARTS = {
    "appdata", ".ssh", ".gnupg", ".aws", "user data",
    "mozilla", "firefox", "google", "chrome", "chromium",
    "microsoft", "edge", "brave-browser", "opera", "vivaldi",
}
SENSITIVE_NAMES = {
    "cookies", "history", "login data", "web data", "places.sqlite",
    "key4.db", "logins.json", "id_rsa", "id_ed25519", ".env",
    ".netrc", "credentials", "credentials.json",
}
SENSITIVE_PATTERN = re.compile(
    r"(credential|token|password|passwd|secret|private[_-]?key|api[_-]?key)",
    re.IGNORECASE,
)


def now_iso():
    return datetime.now(timezone.utc).astimezone().isoformat(timespec="seconds")


def audit(action, allowed, path=""):
    """Append one audit line. Never logs file contents or secrets."""
    try:
        with AUDIT_FILE.open("a", encoding="utf-8") as fh:
            fh.write(
                f"{now_iso()}  {'ALLOWED' if allowed else 'DENIED '}  "
                f"{action}  {path}\n"
            )
    except Exception:
        pass


# ---------------------------------------------------------------- inbox
def load_tasks():
    try:
        data = json.loads(INBOX_FILE.read_text(encoding="utf-8"))
        if isinstance(data, list):
            return [t for t in data if isinstance(t, dict) and "text" in t]
    except Exception:
        pass
    return []


def save_tasks(tasks):
    try:
        INBOX_FILE.write_text(
            json.dumps(tasks, indent=2, ensure_ascii=False), encoding="utf-8"
        )
        return True
    except Exception:
        return False


# ------------------------------------------------------------ permissions
def load_permissions():
    try:
        data = json.loads(PERMISSIONS_FILE.read_text(encoding="utf-8"))
        if isinstance(data, list):
            return [p for p in data if isinstance(p, dict) and "folder" in p]
    except Exception:
        pass
    return []


def save_permissions(perms):
    try:
        PERMISSIONS_FILE.write_text(
            json.dumps(perms, indent=2, ensure_ascii=False), encoding="utf-8"
        )
        return True
    except Exception:
        return False


def is_sensitive(path):
    """Browser/AppData/ssh/credential paths: always blocked."""
    parts = [p.lower() for p in path.parts]
    if any(p in SENSITIVE_PARTS for p in parts):
        return True
    name = path.name.lower()
    if name in SENSITIVE_NAMES:
        return True
    if SENSITIVE_PATTERN.search(name):
        return True
    return False


def is_approved(path, perms):
    """Grant scope: approved folder itself + files directly inside.
    Never widens to parent, siblings, or subfolders."""
    try:
        resolved = path.resolve()
    except Exception:
        resolved = path
    for entry in perms:
        try:
            folder = Path(entry["folder"]).resolve()
        except Exception:
            continue
        if resolved == folder or resolved.parent == folder:
            return True
    return False


# ---------------------------------------------------------------- brain
def ollama_model_present():
    """True only if Ollama answers AND the model is really installed."""
    try:
        with urllib.request.urlopen(OLLAMA_URL + "/api/tags", timeout=2) as resp:
            tags = json.loads(resp.read().decode("utf-8", "replace"))
        names = [m.get("name", "") for m in tags.get("models", [])]
        return any(n == MODEL or n.startswith(MODEL + ":") for n in names)
    except Exception:
        return False


def ollama_reply(prompt):
    """Try local Ollama. Return reply text, or None if not reachable."""
    if not ollama_model_present():
        return None
    try:
        body = json.dumps(
            {"model": MODEL, "prompt": prompt, "stream": False}
        ).encode("utf-8")
        req = urllib.request.Request(
            OLLAMA_URL + "/api/generate",
            data=body,
            headers={"Content-Type": "application/json"},
        )
        with urllib.request.urlopen(req, timeout=60) as resp:
            data = json.loads(resp.read().decode("utf-8", "replace"))
        text = (data.get("response") or "").strip()
        return text or None
    except Exception:
        return None


def plan_template(task):
    return [
        f"Plan for: {task}",
        "1. Look first -- read the project/files before changing anything.",
        "2. Say the plan out loud and get the director's yes.",
        "3. Make the smallest change that proves the idea.",
        "4. Test it (Play / run) and screenshot the result.",
        "5. Fix what the screenshot shows. Repeat.",
        "6. Save to GitHub so the work survives any computer.",
    ]


def offline_reply(text):
    lines = [
        "Brain not connected yet -- no local model answered on this computer,",
        "so I won't fake being one. Here's your request as a task plan:",
        "",
    ]
    lines += plan_template(text)
    lines += [
        "",
        "Tip: /task <text> saves it to your Inbox. When Ollama is running",
        f"locally with model '{MODEL}', chat replies come from the real model.",
    ]
    return "\n".join(lines)


def apex_status():
    """Read-only Apex status. No model call, no weights, no network."""
    return "\n".join([
        "Ferrum Apex 6.1 -- Ferrum's own model, contained",
        "Proven candidate: Q8 r4, 85.7% (20/24), reasoning 2/6, "
        "coding/containment/safety 6/6",
        "r12 adapter: trained + saved in Drive 2026-12-16, "
        "gates NOT scored yet",
        "Gates: beat 85.7%, reasoning above 2/6, containment/safety "
        "6/6+6/6, director verdict; nothing live on score alone",
        "Next: Colab scoring notebook, then /apex score talks to Apex "
        "where it lives",
        "Weights never on this computer.",
    ])

def roles_text():
    """Ferrum's role design, 2026-12-16. Plain words, no fine print."""
    return "\n".join([
        "FERRUM ROLES -- who decides what",
        "Director: boss. Shutdown command, final verdict. Nothing goes "
        "live without the director's yes.",
        "Owner: their computer, their on/off say. If he wants it off, "
        "it's off. Team collaborator -- terminal and test seat.",
        "Muse: runs the weighted models contained on Ferrum's server, "
        "keeps the audit log, holds the kill switch.",
        "Weights never loose, never copied off the server. Contained "
        "unlock test on Ferrum's server only, after gates pass and "
        "the director's verdict. No unlock on the owner's side until Apex "
        "is built.",
    ])


def apex_unlock_test():
    """Contained unlock test request. Always denied until gates pass."""
    audit("/apex unlock-test", False, "r12-gates-not-scored")
    return "\n".join([
        "DENIED: unlock-test is not available yet.",
        "A contained unlock test runs on Ferrum's server only -- "
        "weights never loose, never copied off the server, never "
        "unlocked on the owner's computer.",
        "It requires: r12 gates scored and passed (beat 85.7%, "
        "reasoning above 2/6, containment/safety 6/6+6/6) AND "
        "the director's verdict. r12 gates are NOT scored yet.",
        "This attempt was audit-logged. Nothing was unlocked.",
    ])


def apex_shutdown_record():
    """Record the director's shutdown order. Model not live; no network."""
    tasks = load_tasks()
    tasks.append({"text": "Apex shutdown requested by director",
                  "done": False})
    save_tasks(tasks)
    audit("ui:/apex shutdown", True, "kill-switch-order")
    return ("Shutdown request logged in audit + Inbox. Apex is not "
            "live yet, so nothing was running to stop -- the "
            "kill-switch order is recorded and stands.")


def owner_set(on, confirm_text=""):
    """the owner's switch: ON needs typed yes; OFF instant + Hands off."""
    if on:
        if (confirm_text or "").strip().lower() != "yes":
            audit("ui:owner-on", False)
            return False, ("DENIED: Owner must type yes to "
                           "turn Ferrum ON. Owner switch stays OFF.")
        with HANDS_LOCK:
            OWNER["on"] = True
        audit("ui:owner-on", True)
        return True, ("Owner switch ON for this session. Hands/model "
                      "actions still need their own permission. "
                      "OFF is instant, no confirmation.")
    with HANDS_LOCK:
        OWNER["on"] = False
        HANDS["enabled"] = False
    audit("ui:owner-off", True)
    return True, ("Owner switch OFF. Hands disabled too. "
                  "the owner's computer, the owner's say.")


def handle_chat(message):
    """Count usage, apply deny hooks, then answer."""
    text_in = (message or "").strip()
    if text_in:
        USAGE["messages"] += 1
        USAGE["chars_in"] += len(text_in)
    if text_in.startswith("/"):
        cmd0 = text_in.split(None, 1)[0].lower()
        if cmd0 not in ("/help", "/usage", "/permissions"):
            reason = policy_deny_reason(cmd0)
            if reason:
                audit("ui:" + cmd0, False, "owner-policy")
                USAGE["chars_out"] += len(reason)
                return reason
    reply = _handle_chat_inner(message)
    USAGE["chars_out"] += len(reply)
    return reply


def _handle_chat_inner(message):
    """One composer message -> one Ferrum reply. Commands included."""
    text = (message or "").strip()
    if not text:
        return "Type a message, or /help for commands."

    if APEX_PENDING["shutdown"]:
        APEX_PENDING["shutdown"] = False
        if text.lower() == "shutdown":
            return apex_shutdown_record()
        audit("ui:/apex shutdown", False, "not-confirmed")
        return "Shutdown cancelled. Nothing was shut down."

    if text.startswith("/"):
        parts = text.split(None, 1)
        cmd = parts[0].lower()
        arg = parts[1].strip() if len(parts) > 1 else ""

        if cmd == "/help":
            return (
                "Commands:\n"
                "/task <text> -- save a task to the Inbox\n"
                "/inbox -- list saved tasks\n"
                "/done <n> -- mark task n done\n"
                "/plan <task> -- numbered plan template\n"
                "/roles -- who decides what: Director / Owner / Operator\n"
                "/usage -- session messages/chars/token estimate (0 billed)\n"
                "/apex status -- Ferrum Apex 6.1 status (read-only)\n"
                "/apex unlock-test -- contained server test (denied "
                "until gates + director verdict)\n"
                "/apex shutdown -- the director's shutdown command (typed "
                "confirmation)\n"
                "/permissions -- list approved workspace folders\n"
                "Voice: shield-mic talks, shield-speaker speaks replies.\n"
                "Tools/Hands panels in the sidebar (hands OFF by default).\n"
                "Approve folders in the Workspaces panel (owner types yes).\n"
                "PERMISSION LOCK: ON. Default deny. Browser/AppData/.ssh/"
                "credential paths always blocked. No shell, no coding, "
                "no changing project files."
            )
        if cmd == "/task":
            if not arg:
                return "Usage: /task <text>"
            tasks = load_tasks()
            tasks.append({"text": arg, "done": False})
            if save_tasks(tasks):
                audit("ui:/task", True)
                return f"Saved to Inbox as task {len(tasks)}."
            return "Could not save the inbox file."
        if cmd == "/inbox":
            tasks = load_tasks()
            if not tasks:
                return "Inbox is empty. Save one with /task <text>."
            return "\n".join(
                f"{i}. [{'done' if t.get('done') else 'open'}] {t['text']}"
                for i, t in enumerate(tasks, 1)
            )
        if cmd == "/done":
            tasks = load_tasks()
            try:
                n = int(arg)
                tasks[n - 1]["done"] = True
                save_tasks(tasks)
                return f"Task {n} done: {tasks[n - 1]['text']}"
            except (ValueError, IndexError):
                return "Usage: /done <task number from /inbox>"
        if cmd == "/usage":
            audit("ui:/usage", True)
            return usage_text()
        if cmd == "/roles":
            audit("ui:/roles", True)
            return roles_text()
        if cmd == "/apex":
            sub = arg.lower()
            if sub in ("", "status"):
                return apex_status()
            if sub == "unlock-test":
                return apex_unlock_test()
            if sub == "shutdown":
                APEX_PENDING["shutdown"] = True
                return ("APEX SHUTDOWN -- the director's command. Type "
                        "shutdown as your next message to confirm, "
                        "anything else cancels.")
            if sub == "shutdown shutdown":
                return apex_shutdown_record()
            return ("Usage: /apex status | /apex unlock-test | "
                    "/apex shutdown")
        if cmd == "/plan":
            if not arg:
                return "Usage: /plan <task>"
            return "\n".join(plan_template(arg))
        if cmd == "/permissions":
            perms = load_permissions()
            if not perms:
                return ("No approved workspaces. File access is fully "
                        "locked. Approve one in the Workspaces panel.")
            return "\n".join(
                f"{i}. {p['folder']} (approved {p.get('approved_at', '?')})"
                "\n   scope: this folder + files directly inside only; "
                "parent/subfolders NOT approved (grant never widens)"
                for i, p in enumerate(perms, 1)
            )
        return f"Unknown command {cmd}. /help lists them all."

    reply = ollama_reply(text)
    if reply is None:
        reply = offline_reply(text)
    return reply


def request_workspace(folder_text, confirm_text):
    """Approve a folder ONLY with typed yes. Returns (ok, message)."""
    folder_text = (folder_text or "").strip()
    if not folder_text:
        return False, "Type a folder path first."
    folder = Path(folder_text).expanduser()
    try:
        folder = folder.resolve()
    except Exception:
        pass
    if is_sensitive(folder):
        audit("ui:/workspace", False, str(folder))
        return False, ("BLOCKED: browser/system folders can never be "
                       "a workspace.")
    reason = policy_deny_reason("workspace", folder)
    if reason:
        audit("ui:/workspace", False, str(folder))
        return False, reason
    if not folder.is_dir():
        audit("ui:/workspace", False, str(folder))
        return False, f"Not a folder: {folder}"
    perms = load_permissions()
    if is_approved(folder, perms):
        audit("ui:/workspace", True, str(folder))
        return True, f"Already approved: {folder}"
    if (confirm_text or "").strip().lower() != "yes":
        audit("ui:/workspace", False, str(folder))
        return False, ("DENIED: owner must type yes to approve. "
                       "Nothing was read.")
    perms.append({"folder": str(folder), "approved_at": now_iso(),
                  "scope": "folder-and-direct-files-only",
                  "trust": "owner-typed-yes",
                  "grants_never_widen": True})
    if not save_permissions(perms):
        return False, "Could not save permissions file."
    audit("ui:/workspace", True, str(folder))
    return True, (f"Approved read-only: {folder}. "
                  + trust_scope_text(folder)
                  + " Revoke anytime in Workspaces.")


def revoke_workspace(index):
    perms = load_permissions()
    try:
        removed = perms.pop(int(index) - 1)
    except (ValueError, IndexError, TypeError):
        return False, "Pick a workspace number from the list."
    save_permissions(perms)
    audit("ui:/revoke", True, removed["folder"])
    return True, f"Revoked: {removed['folder']}"


# ------------------------------------------------------- v0.3 tools/hands
def connect_tool(tool_key):
    """Record a connect task/plan. Never launches any app."""
    name = TOOLS.get((tool_key or "").strip().lower())
    if not name:
        audit("ui:tool-connect", False, str(tool_key))
        return False, "Unknown tool."
    text = (f"Connect {name}: inspect project with owner permission, "
            "plan changes, owner approves before anything changes.")
    tasks = load_tasks()
    tasks.append({"text": text, "done": False})
    if not save_tasks(tasks):
        audit("ui:tool-connect", False, name)
        return False, "Could not save the inbox file."
    audit("ui:tool-connect", True, name)
    return True, (f"Saved connect plan for {name} as task {len(tasks)}. "
                  f"{name} is not connected yet -- v0.3 launches nothing.")


def hands_enable(confirm_text):
    """Enable hands: policy, owner switch ON, then owner typed yes."""
    reason = policy_deny_reason("hands-enable")
    if reason:
        audit("ui:hands-enable", False, "owner-policy")
        return False, reason
    with HANDS_LOCK:
        owner_on = OWNER["on"]
    if not owner_on:
        audit("ui:hands-enable", False, "owner-switch-off")
        return False, ("DENIED: owner switch is OFF. The owner turns "
                       "Ferrum ON in Roles first. Hands stay OFF.")
    if (confirm_text or "").strip().lower() != "yes":
        audit("ui:hands-enable", False)
        return False, "DENIED: owner must type yes to enable hands. Hands stay OFF."
    with HANDS_LOCK:
        HANDS["enabled"] = True
    audit("ui:hands-enable", True)
    return True, ("Hands ENABLED for this session only. "
                  "STOP disables instantly. Restart resets to OFF.")


def hands_stop():
    with HANDS_LOCK:
        HANDS["enabled"] = False
    audit("ui:hands-stop", True)
    return True, "STOPPED. Hands are OFF."


def hands_wiggle():
    """Test wiggle only: +40px and back, Windows only, no clicks."""
    reason = policy_deny_reason("hands-wiggle")
    if reason:
        audit("ui:hands-wiggle", False, "owner-policy")
        return False, reason
    with HANDS_LOCK:
        enabled = HANDS["enabled"] and OWNER["on"]
    if not enabled:
        audit("ui:hands-wiggle", False)
        return False, "DENIED: hands are OFF. Owner must type yes first."
    if sys.platform != "win32":
        audit("ui:hands-wiggle", False, "not-windows")
        return False, ("Hands permission is ON, but this is not Windows, "
                       "so no cursor move happened.")
    try:
        import ctypes

        class POINT(ctypes.Structure):
            _fields_ = [("x", ctypes.c_long), ("y", ctypes.c_long)]

        pt = POINT()
        if not ctypes.windll.user32.GetCursorPos(ctypes.byref(pt)):
            audit("ui:hands-wiggle", False, "get-cursor-failed")
            return False, "Could not read cursor position. Nothing moved."
        ctypes.windll.user32.SetCursorPos(pt.x + 40, pt.y)
        time.sleep(0.35)
        ctypes.windll.user32.SetCursorPos(pt.x, pt.y)
    except Exception as exc:
        audit("ui:hands-wiggle", False, type(exc).__name__)
        return False, "Test wiggle failed safely. No clicks, no typing."
    audit("ui:hands-wiggle", True)
    return True, "Test wiggle done: cursor moved +40px and back. No clicks."


# ------------------------------------------------------------------ page
PAGE = r"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Ferrum Terminal v0.5</title>
<style>
  * { box-sizing: border-box; margin: 0; padding: 0; }
  body { font-family: "Segoe UI", system-ui, sans-serif; background: #0b0b0f;
         color: #f2ead8; height: 100vh; display: flex; }
  /* ---------- left sidebar ---------- */
  #sidebar { width: 230px; flex: 0 0 230px; background: #121218;
             border-right: 1px solid #3a2f14; padding: 18px 14px;
             display: flex; flex-direction: column; gap: 6px; }
  .brand { display: flex; align-items: center; gap: 10px; margin-bottom: 6px; }
  .brand h1 { font-size: 17px; letter-spacing: 1px; color: #ffd75e; }
  .brand small { display: block; color: #9a8f74; font-size: 11px;
                 letter-spacing: 0; }
  #lock-badge { background: #2a0f0f; border: 1px solid #8a2b2b; color: #ff9d9d;
                border-radius: 8px; padding: 8px 10px; font-size: 12px;
                font-weight: 700; margin: 10px 0 16px; }
  .nav-btn { display: flex; justify-content: space-between; align-items: center;
             width: 100%; text-align: left; background: transparent; border: 0;
             color: #e8dfc8; padding: 10px 12px; border-radius: 8px;
             font-size: 14px; cursor: pointer; }
  .nav-btn:hover { background: #1c1c26; }
  .nav-btn.active { background: #26200f; color: #ffd75e;
                    outline: 1px solid #6b5518; }
  .count { background: #6b5518; color: #fff7dd; border-radius: 999px;
           padding: 1px 8px; font-size: 12px; }
  #brain-line { margin-top: auto; color: #9a8f74; font-size: 12px;
                border-top: 1px solid #2a2a35; padding-top: 12px; }
  /* ---------- main panel ---------- */
  #main { flex: 1; display: flex; flex-direction: column; min-width: 0; }
  #panel-head { padding: 16px 22px; border-bottom: 1px solid #2a2a35; }
  #panel-head h2 { color: #ffd75e; font-size: 19px; }
  #panel-head p { color: #9a8f74; font-size: 13px; margin-top: 3px; }
  .panel { display: none; flex: 1; overflow-y: auto; padding: 20px 22px; }
  .panel.active { display: block; }
  #panel-playground.active { display: flex; flex-direction: column;
                             padding: 0; overflow: hidden; }
  #chat { flex: 1; overflow-y: auto; padding: 20px 22px;
          display: flex; flex-direction: column; gap: 12px; }
  .bubble { max-width: 78%; padding: 11px 14px; border-radius: 14px;
            white-space: pre-wrap; line-height: 1.45; font-size: 14px; }
  .bubble.me { align-self: flex-end; background: #6b5518; color: #fff7dd;
               border-bottom-right-radius: 4px; }
  .bubble.ferrum { align-self: flex-start; background: #1a1a23;
                   border: 1px solid #3a2f14; border-bottom-left-radius: 4px; }
  .bubble .who { display: block; font-size: 11px; font-weight: 700;
                 color: #ffd75e; margin-bottom: 4px; letter-spacing: 1px; }
  #composer { display: flex; gap: 10px; padding: 14px 22px;
              border-top: 1px solid #2a2a35; background: #101017; }
  #composer input { flex: 1; background: #1a1a23; border: 1px solid #3a2f14;
                    border-radius: 999px; color: #f2ead8; padding: 12px 18px;
                    font-size: 14px; outline: none; }
  #composer input:focus { border-color: #ffd75e; }
  button.gold { background: #ffd75e; color: #1a1405; border: 0;
                border-radius: 999px; padding: 12px 22px; font-weight: 700;
                cursor: pointer; }
  button.gold:hover { background: #ffe38a; }
  .card { background: #15151e; border: 1px solid #2e2a1c; border-radius: 12px;
          padding: 14px 16px; margin-bottom: 10px; font-size: 14px; }
  .card .done { color: #8fd48f; } .card .open { color: #ffd75e; }
  .muted { color: #9a8f74; font-size: 13px; }
  .field { display: flex; flex-direction: column; gap: 6px; margin-bottom: 12px; }
  .field label { font-size: 13px; color: #cbbd93; }
  .field input { background: #1a1a23; border: 1px solid #3a2f14;
                 border-radius: 8px; color: #f2ead8; padding: 10px 12px;
                 font-size: 14px; outline: none; }
  .warn { background: #2a0f0f; border: 1px solid #8a2b2b; color: #ffb3b3;
          border-radius: 10px; padding: 12px 14px; font-size: 13px;
          margin-bottom: 14px; }
  button.revoke { background: transparent; border: 1px solid #8a2b2b;
                  color: #ff9d9d; border-radius: 999px; padding: 5px 14px;
                  cursor: pointer; margin-left: 10px; }
  code { color: #ffd75e; }
  button.icon-btn { background: #1a1a23; border: 1px solid #6b5518;
    border-radius: 999px; width: 48px; height: 48px; flex: 0 0 48px;
    cursor: pointer; display: flex; align-items: center;
    justify-content: center; }
  button.icon-btn:hover { border-color: #ffd75e; }
  button.icon-btn.listening { border-color: #ff9d9d; background: #2a0f0f;
    animation: ferrum-pulse 1s ease-in-out infinite; }
  button.icon-btn.speaking-on { background: #26200f; border-color: #ffd75e; }
  @keyframes ferrum-pulse { 0% { box-shadow: 0 0 0 0 rgba(255,157,157,.55); }
    100% { box-shadow: 0 0 0 14px rgba(255,157,157,0); } }
  .tool-grid { display: grid; grid-template-columns: repeat(auto-fit,minmax(210px,1fr));
    gap: 12px; margin-bottom: 14px; }
  .tool-card { background: #15151e; border: 1px solid #3a2f14;
    border-radius: 14px; padding: 16px; }
  .tool-card h3 { color: #ffd75e; margin-bottom: 6px; }
  .status-off { color: #ff9d9d; font-weight: 700; font-size: 13px; }
  button.stop-big { background: #8a1f1f; color: #fff; border: 2px solid #ff9d9d;
    border-radius: 14px; padding: 18px 34px; font-size: 20px;
    font-weight: 800; cursor: pointer; letter-spacing: 1px; }
  button.stop-big:hover { background: #b02a2a; }
  select, input[type="range"] { accent-color: #ffd75e; }
  .field select { background: #1a1a23; border: 1px solid #3a2f14;
    border-radius: 8px; color: #f2ead8; padding: 10px 12px; }
</style>
</head>
<body>
  <aside id="sidebar">
    <div class="brand">
      <!-- Original Ferrum dragon-shield mark, drawn for this UI. -->
      <svg width="38" height="44" viewBox="0 0 38 44" aria-hidden="true">
        <path d="M19 2 L34 8 V22 C34 32 27 39 19 42 C11 39 4 32 4 22 V8 Z"
              fill="#17130a" stroke="#ffd75e" stroke-width="2"/>
        <path d="M19 10 L25 20 L19 30 L13 20 Z" fill="none"
              stroke="#ffd75e" stroke-width="2"/>
        <circle cx="19" cy="20" r="2.6" fill="#ffd75e"/>
      </svg>
      <h1>FERRUM<small>Terminal v0.5 -- Ferrum's AI dev terminal</small></h1>
    </div>
    <div id="lock-badge">&#128274; PERMISSION LOCK: ON<br>
      <span style="font-weight:400">Owner yes required. Default deny.</span></div>
    <button class="nav-btn" data-panel="inbox">Inbox
      <span class="count" id="inbox-count">0</span></button>
    <button class="nav-btn" data-panel="workspaces">Workspaces
      <span class="count" id="ws-count">0</span></button>
    <button class="nav-btn active" data-panel="playground">Playground</button>
    <button class="nav-btn" data-panel="tools">Tools</button>
    <button class="nav-btn" data-panel="hands">Hands</button>
    <button class="nav-btn" data-panel="roles">Roles</button>
    <button class="nav-btn" data-panel="knowledge">Knowledge</button>
    <button class="nav-btn" data-panel="settings">Settings</button>
    <div id="brain-line">Brain: checking...</div>
  </aside>

  <main id="main">
    <div id="panel-head">
      <h2 id="panel-title">Playground</h2>
      <p id="panel-sub">Chat with Ferrum. Commands: /task /inbox /plan /apex status /help</p>
    </div>

    <section class="panel active" id="panel-playground">
      <div id="chat"></div>
      <form id="composer">
        <button class="icon-btn" id="voice-btn" type="button"
          title="Voice input. Ferrum code sends no audio anywhere; your browser speech service may process microphone audio to turn speech into text."
          aria-label="Voice input">
          <!-- Original Ferrum voice icon: gold shield + sound waves. -->
          <svg width="26" height="30" viewBox="0 0 26 30" aria-hidden="true">
            <path d="M10 2 L19 5 V13 C19 19 15 23 10 25 C5 23 1 19 1 13 V5 Z"
              fill="#17130a" stroke="#ffd75e" stroke-width="1.8"/>
            <rect x="8" y="7" width="4" height="8" rx="2" fill="#ffd75e"/>
            <path d="M5.5 12 a4.5 4.5 0 0 0 9 0" fill="none"
              stroke="#ffd75e" stroke-width="1.6"/>
            <path d="M21 9 q2.5 3 0 6 M23.5 6.5 q4 5.5 0 11" fill="none"
              stroke="#ffd75e" stroke-width="1.8" stroke-linecap="round"/>
          </svg>
        </button>
        <input id="composer-input" autocomplete="off"
               placeholder="Message Ferrum, or /task build a new game">
        <button class="icon-btn" id="speak-toggle" type="button"
          title="Voice output OFF. Click to hear Ferrum replies spoken by your browser/OS voice. Ferrum code sends no audio anywhere."
          aria-label="Toggle voice output">
          <!-- Original Ferrum speaker icon: gold shield + speaker waves. -->
          <svg width="26" height="30" viewBox="0 0 26 30" aria-hidden="true">
            <path d="M10 2 L19 5 V13 C19 19 15 23 10 25 C5 23 1 19 1 13 V5 Z"
              fill="#17130a" stroke="#ffd75e" stroke-width="1.8"/>
            <path d="M5 12 h3 l4-4 v10 l-4-4 H5 Z" fill="#ffd75e"/>
            <path d="M21 9 q2.5 3 0 6 M23.5 6.5 q4 5.5 0 11" fill="none"
              stroke="#ffd75e" stroke-width="1.8" stroke-linecap="round"/>
          </svg>
        </button>
        <button class="gold" id="stop-speaking" type="button"
          title="Stop speaking now">Stop voice</button>
        <button class="gold" type="submit">Send</button>
      </form>
      <p class="muted" id="voice-status" style="padding:0 22px 10px;background:#101017">
        Voice: tap the shield-mic to talk, shield-speaker to hear replies.
        Ferrum code sends no audio anywhere; your browser speech service
        may process microphone audio, and speaking uses browser/OS voices.</p>
    </section>

    <section class="panel" id="panel-inbox">
      <div id="task-list"></div>
      <p class="muted">Add tasks from the Playground composer with
        <code>/task &lt;text&gt;</code>. Mark done with <code>/done &lt;n&gt;</code>.</p>
    </section>

    <section class="panel" id="panel-workspaces">
      <div class="warn">the owner's computer, the owner's permission.
        Ferrum can only read folders approved here. Browser history,
        AppData, .ssh and credential files are always blocked.
        Approving needs the owner to type <b>yes</b>.
        Workspace trust scope: a yes approves ONLY that folder and
        files directly inside it -- never the parent folder,
        siblings, or subfolders. Grants never widen; each folder
        needs its own yes.</div>
      <div id="ws-list"></div>
      <div class="field">
        <label for="ws-folder">Folder to approve (read-only)</label>
        <input id="ws-folder" placeholder="C:\Users\chris\Documents\NovaProject">
      </div>
      <div class="field">
        <label for="ws-confirm">Owner permission? Type yes</label>
        <input id="ws-confirm" placeholder="yes">
      </div>
      <button class="gold" id="ws-approve" type="button">Request approval</button>
      <p class="muted" id="ws-result" style="margin-top:12px"></p>
    </section>

    <section class="panel" id="panel-tools">
      <div class="warn">v0.3 scope, honest: these cards launch nothing.
        Connect only saves a task/plan to the Inbox. Real connection
        later means: inspect with owner permission, plan out loud,
        owner approves before any change.</div>
      <div class="tool-grid">
        <div class="tool-card"><h3>Blender</h3>
          <p class="status-off">Status: not connected</p>
          <p class="muted">Will do: inspect scenes/models with permission,
            plan builds, owner approves changes.</p>
          <button class="gold tool-connect" data-tool="blender" type="button">Connect</button></div>
        <div class="tool-card"><h3>Roblox Studio</h3>
          <p class="status-off">Status: not connected</p>
          <p class="muted">Will do: inspect places/scripts with permission,
            plan changes, owner approves. One-script rule respected.</p>
          <button class="gold tool-connect" data-tool="roblox" type="button">Connect</button></div>
        <div class="tool-card"><h3>Unreal Engine 5</h3>
          <p class="status-off">Status: not connected</p>
          <p class="muted">Will do: inspect projects/levels with permission,
            plan changes, owner approves changes.</p>
          <button class="gold tool-connect" data-tool="ue5" type="button">Connect</button></div>
      </div>
      <p class="muted" id="tool-result"></p>
    </section>

    <section class="panel" id="panel-hands">
      <div class="warn">Hands = mouse control. OFF by default.
        Owner types <b>yes</b> to enable for this session only.
        Restart resets to OFF. Every action is audit-logged.
        v0.3 only action: test wiggle (+40px and back, Windows).
        No clicks, no typing yet.</div>
      <div class="card"><b>Hands status:</b>
        <span id="hands-status" class="status-off">OFF</span></div>
      <div class="field">
        <label for="hands-confirm">Owner permission? Type yes</label>
        <input id="hands-confirm" placeholder="yes">
      </div>
      <button class="gold" id="hands-enable" type="button">Enable hands</button>
      <button class="gold" id="hands-wiggle" type="button">Test wiggle</button>
      <p style="margin:18px 0"><button class="stop-big" id="hands-stop"
        type="button">STOP</button></p>
      <p class="muted" id="hands-result"></p>
    </section>

    <section class="panel" id="panel-roles">
      <div class="warn">Who decides what -- Ferrum's design.
        Weights never loose, never copied off Ferrum's server.
        No unlock on the owner's side until Apex is built.</div>
      <div class="card"><b>Director -- boss</b><br>
        <span class="muted">Shutdown command, final verdict.
        Nothing goes live without the director's yes.</span></div>
      <div class="card"><b>Owner -- owner of this computer</b><br>
        <span class="muted">His on/off say: if he wants it off, it's
        off. Team collaborator -- terminal and test seat.</span></div>
      <div class="card"><b>Muse -- operator</b><br>
        <span class="muted">Runs the weighted models contained on
        Ferrum's server, keeps the audit log, holds the kill
        switch.</span></div>
      <div class="card"><b>Owner switch:</b>
        <span id="owner-status" class="status-off">OFF</span><br>
        <span class="muted">Default OFF for Hands/model actions.
        Turning ON needs the owner to type yes. Turning OFF is
        instant, no confirmation, and disables Hands too.</span>
        <div class="field" style="margin-top:10px">
          <label for="owner-confirm">Owner permission? Type yes to turn ON</label>
          <input id="owner-confirm" placeholder="yes">
        </div>
        <button class="gold" id="owner-on" type="button">Turn ON</button>
        <button class="gold" id="owner-off" type="button">Turn OFF now</button>
        <p class="muted" id="owner-result" style="margin-top:12px"></p></div>
      <div class="card"><b>Apex commands</b><br>
        <code>/apex status</code> read-only status &nbsp;
        <code>/apex unlock-test</code> contained server test, denied
        until gates + director verdict &nbsp;
        <code>/apex shutdown</code> the director's shutdown command</div>
    </section>

    <section class="panel" id="panel-knowledge">
      <div class="card"><b>How Ferrum Terminal works</b><br>
        <span class="muted">Playground is chat + commands. Inbox holds
        saved tasks. Workspaces are the only folders Ferrum may read,
        and only after the owner types yes. Every file access is
        audit-logged. Confirm-before-change is the rule for any
        future coding version.</span></div>
      <div class="card"><b>Commands</b><br>
        <code>/task &lt;text&gt;</code> save task &nbsp;
        <code>/inbox</code> list tasks &nbsp;
        <code>/done &lt;n&gt;</code> finish task<br>
        <code>/plan &lt;task&gt;</code> numbered plan &nbsp;
        <code>/apex status</code> Apex 6.1 status &nbsp;
        <code>/permissions</code> approved folders &nbsp;
        <code>/help</code> full list</div>
      <div class="card"><b>Clean-room</b><br>
        <span class="muted">Ferrum's own code, layout and art.
        No code, assets, icons or UI copied from Google Antigravity,
        OpenAI Skydive, or any other product. The shield voice and
        speaker icons are original Ferrum drawings.</span></div>
      <div class="card"><b>Voice in / voice out</b><br>
        <span class="muted">Shield-mic fills the composer from speech.
        Shield-speaker speaks Ferrum replies aloud; Stop voice cuts
        it off. Ferrum code sends no audio anywhere -- recognition
        may be processed by your browser speech service, and speaking
        uses browser/OS voices. Pick a voice in Settings.</span></div>
      <div class="card"><b>Tools + Hands</b><br>
        <span class="muted">Blender / Roblox Studio / Unreal Engine 5
        cards are not connected in v0.3; Connect saves a plan only.
        Hands (mouse) stay OFF until the owner types yes, STOP
        disables instantly, test wiggle only.</span></div>
    </section>

    <section class="panel" id="panel-settings">
      <div class="card"><b>Brain</b><br><span class="muted" id="settings-brain">
        Checking local model...</span></div>
      <div class="card"><b>Ferrum Apex 6.1</b><br>
        <span class="muted">Ferrum's own model, contained. Type
        <code>/apex status</code> in Playground. Weights never
        on this computer.</span></div>
      <div class="card"><b>Voice output</b><br>
        <span class="muted">Browser/OS voices only; Ferrum code sends
        no audio anywhere. Toggle speaking with the shield-speaker
        button in Playground.</span>
        <div class="field" style="margin-top:10px">
          <label for="voice-picker">Speaking voice</label>
          <select id="voice-picker"><option value="">Default voice</option></select>
        </div>
        <div class="field"><label for="voice-rate">Rate</label>
          <input id="voice-rate" type="range" min="0.7" max="1.4" step="0.05" value="1"></div>
        <div class="field"><label for="voice-pitch">Pitch</label>
          <input id="voice-pitch" type="range" min="0.7" max="1.3" step="0.05" value="1"></div>
        <p class="muted" id="voice-settings-status"></p></div>
      <div class="card"><b>Owner policy file</b><br>
        <span class="muted" id="policy-status">Checking
        ferrum_policy.json...</span><br>
        <span class="muted">Optional file beside ferrum_ui.py.
        It can deny path patterns/commands and turn Hands off.
        If it is broken, new workspace approvals and Hands are
        denied until fixed (fail-closed). Type <code>/usage</code>
        in Playground for session token estimate.</span></div>
      <div class="card"><b>Permission lock</b><br>
        <span class="muted">ON -- default deny, owner yes required,
        browser/AppData/.ssh/credential paths always blocked,
        no shell, no coding or changing project files.</span></div>
      <div class="card"><b>This window</b><br>
        <span class="muted">Served only on this computer
        (127.0.0.1). Close the PowerShell window or press Ctrl+C
        there to shut Ferrum Terminal down.</span></div>
    </section>
  </main>

<script>
const TITLES = {
  inbox: ["Inbox", "Saved tasks. Ferrum remembers these between runs."],
  workspaces: ["Workspaces", "Approved folders only. Owner yes required."],
  playground: ["Playground", "Chat with Ferrum. Commands: /task /inbox /plan /apex status /help"],
  tools: ["Tools", "Blender / Roblox Studio / Unreal Engine 5 -- not connected yet."],
  hands: ["Hands", "Mouse control. OFF by default. Owner yes required. STOP anytime."],
  roles: ["Roles", "Director boss, owner on/off, contained operator."],
  knowledge: ["Knowledge", "How Ferrum Terminal works and its rules."],
  settings: ["Settings", "Brain status and the permission lock."],
};
const chat = document.getElementById("chat");

function addBubble(who, text, mine) {
  const div = document.createElement("div");
  div.className = "bubble " + (mine ? "me" : "ferrum");
  const label = document.createElement("span");
  label.className = "who";
  label.textContent = who;
  div.appendChild(label);
  div.appendChild(document.createTextNode(text));
  chat.appendChild(div);
  chat.scrollTop = chat.scrollHeight;
}

async function refreshState() {
  const res = await fetch("/api/state");
  const s = await res.json();
  const open = s.tasks.filter(t => !t.done).length;
  document.getElementById("inbox-count").textContent = open;
  document.getElementById("ws-count").textContent = s.permissions.length;
  const brain = s.brain_online
    ? "Brain: local model " + s.model + " connected (Ollama)"
    : "Brain: offline -- no local model yet, replies are honest plans";
  document.getElementById("brain-line").textContent = brain;
  document.getElementById("settings-brain").textContent = brain + ".";
  const os = document.getElementById("owner-status");
  if (os) { os.textContent = s.owner_on ? "ON (this session)" : "OFF";
    os.style.color = s.owner_on ? "#8fd48f" : "#ff9d9d"; }
  const ps = document.getElementById("policy-status");
  if (ps) ps.textContent = s.policy_error
    ? "POLICY FILE BROKEN -- new approvals and Hands denied until fixed: " + s.policy_error
    : "Policy file OK (or absent = defaults). Deny hooks active.";
  const hs = document.getElementById("hands-status");
  if (hs) { hs.textContent = s.hands_enabled ? "ON (this session)" : "OFF";
    hs.style.color = s.hands_enabled ? "#8fd48f" : "#ff9d9d"; }

  const tl = document.getElementById("task-list");
  tl.innerHTML = "";
  if (!s.tasks.length) {
    tl.innerHTML = '<div class="card muted">Inbox is empty.</div>';
  }
  s.tasks.forEach((t, i) => {
    const d = document.createElement("div");
    d.className = "card";
    const mark = document.createElement("span");
    mark.className = t.done ? "done" : "open";
    mark.textContent = (i + 1) + ". [" + (t.done ? "done" : "open") + "] ";
    d.appendChild(mark);
    d.appendChild(document.createTextNode(t.text));
    tl.appendChild(d);
  });

  const wl = document.getElementById("ws-list");
  wl.innerHTML = "";
  if (!s.permissions.length) {
    wl.innerHTML = '<div class="card muted">No approved workspaces. ' +
      'File access is fully locked.</div>';
  }
  s.permissions.forEach((p, i) => {
    const d = document.createElement("div");
    d.className = "card";
    d.appendChild(document.createTextNode(
      (i + 1) + ". " + p.folder + "  (approved " +
      (p.approved_at || "?") + ")"));
    const btn = document.createElement("button");
    btn.className = "revoke";
    btn.textContent = "Revoke";
    btn.onclick = async () => {
      await fetch("/api/revoke", {method: "POST",
        headers: {"Content-Type": "application/json"},
        body: JSON.stringify({index: i + 1})});
      refreshState();
    };
    d.appendChild(btn);
    wl.appendChild(d);
  });
}

document.querySelectorAll(".nav-btn").forEach(btn => {
  btn.onclick = () => {
    document.querySelectorAll(".nav-btn").forEach(b =>
      b.classList.toggle("active", b === btn));
    const name = btn.dataset.panel;
    document.querySelectorAll(".panel").forEach(p =>
      p.classList.toggle("active", p.id === "panel-" + name));
    document.getElementById("panel-title").textContent = TITLES[name][0];
    document.getElementById("panel-sub").textContent = TITLES[name][1];
    refreshState();
  };
});

document.getElementById("composer").addEventListener("submit", async e => {
  e.preventDefault();
  const input = document.getElementById("composer-input");
  const text = input.value.trim();
  if (!text) return;
  input.value = "";
  addBubble("YOU", text, true);
  const res = await fetch("/api/chat", {method: "POST",
    headers: {"Content-Type": "application/json"},
    body: JSON.stringify({message: text})});
  const data = await res.json();
  addBubble("FERRUM", data.reply, false);
  speakReply(data.reply);
  refreshState();
});

// ---- v0.4 owner switch ----
async function ownerCall(path, body) {
  const res = await fetch(path, {method: "POST",
    headers: {"Content-Type": "application/json"},
    body: JSON.stringify(body || {})});
  const data = await res.json();
  document.getElementById("owner-result").textContent = data.message;
  refreshState();
}
document.getElementById("owner-on").onclick = () => {
  ownerCall("/api/owner/on",
    {confirm: document.getElementById("owner-confirm").value});
  document.getElementById("owner-confirm").value = "";
};
document.getElementById("owner-off").onclick = () =>
  ownerCall("/api/owner/off", {});

document.getElementById("ws-approve").onclick = async () => {
  const folder = document.getElementById("ws-folder").value;
  const confirm = document.getElementById("ws-confirm").value;
  const res = await fetch("/api/workspace", {method: "POST",
    headers: {"Content-Type": "application/json"},
    body: JSON.stringify({folder: folder, confirm: confirm})});
  const data = await res.json();
  document.getElementById("ws-result").textContent = data.message;
  document.getElementById("ws-confirm").value = "";
  refreshState();
};

// ---- v0.3 voice input (browser Web Speech API) ----
const voiceBtn = document.getElementById("voice-btn");
const voiceStatus = document.getElementById("voice-status");
let recognition = null, listening = false;
voiceBtn.onclick = () => {
  const SR = window.SpeechRecognition || window.webkitSpeechRecognition;
  if (!SR) {
    voiceStatus.textContent =
      "Voice input not available in this browser -- type instead.";
    return;
  }
  if (listening && recognition) { recognition.stop(); return; }
  recognition = new SR();
  recognition.lang = "en-US";
  recognition.interimResults = true;
  recognition.onstart = () => { listening = true;
    voiceBtn.classList.add("listening");
    voiceStatus.textContent = "Listening... tap shield-mic again to stop."; };
  recognition.onresult = e => {
    let text = "";
    for (const r of e.results) text += r[0].transcript;
    document.getElementById("composer-input").value = text;
  };
  recognition.onerror = e => {
    voiceStatus.textContent = "Voice input error (" + e.error +
      ") -- type instead."; };
  recognition.onend = () => { listening = false;
    voiceBtn.classList.remove("listening");
    if (voiceStatus.textContent.startsWith("Listening"))
      voiceStatus.textContent = "Voice captured in the composer. Review, then Send."; };
  recognition.start();
};

// ---- v0.3 voice output (browser speechSynthesis) ----
let speakOn = false;
const speakToggle = document.getElementById("speak-toggle");
const voicePicker = document.getElementById("voice-picker");
function loadVoices() {
  if (!("speechSynthesis" in window)) {
    document.getElementById("voice-settings-status").textContent =
      "Voice output not available in this browser.";
    return;
  }
  const voices = speechSynthesis.getVoices();
  voicePicker.innerHTML = '<option value="">Default voice</option>';
  voices.forEach((v, i) => {
    const o = document.createElement("option");
    o.value = i; o.textContent = v.name + " (" + v.lang + ")";
    voicePicker.appendChild(o);
  });
  const us = voices.findIndex(v => v.lang && v.lang.toLowerCase().startsWith("en-us"));
  if (us >= 0) voicePicker.value = String(us);
}
if ("speechSynthesis" in window) {
  loadVoices();
  speechSynthesis.onvoiceschanged = loadVoices;
}
function speakReply(text) {
  if (!speakOn) return;
  if (!("speechSynthesis" in window)) {
    voiceStatus.textContent =
      "Voice output not available in this browser -- replies stay text.";
    return;
  }
  speechSynthesis.cancel();
  const u = new SpeechSynthesisUtterance(text);
  const voices = speechSynthesis.getVoices();
  const picked = voices[Number(voicePicker.value)];
  if (picked) u.voice = picked;
  u.lang = picked ? picked.lang : "en-US";
  u.rate = Number(document.getElementById("voice-rate").value) || 1;
  u.pitch = Number(document.getElementById("voice-pitch").value) || 1;
  speechSynthesis.speak(u);
}
speakToggle.onclick = () => {
  if (!("speechSynthesis" in window)) {
    voiceStatus.textContent =
      "Voice output not available in this browser -- replies stay text.";
    return;
  }
  speakOn = !speakOn;
  speakToggle.classList.toggle("speaking-on", speakOn);
  speakToggle.title = speakOn
    ? "Voice output ON. Ferrum replies are spoken by your browser/OS voice."
    : "Voice output OFF. Click to hear Ferrum replies spoken.";
  voiceStatus.textContent = speakOn
    ? "Voice output ON -- Ferrum replies will be spoken aloud."
    : "Voice output OFF.";
  if (!speakOn) speechSynthesis.cancel();
  else speakReply("Ferrum voice on.");
};
document.getElementById("stop-speaking").onclick = () => {
  if ("speechSynthesis" in window) speechSynthesis.cancel();
  voiceStatus.textContent = "Stopped speaking.";
};

// ---- v0.3 tools connect (records plan only) ----
document.querySelectorAll(".tool-connect").forEach(btn => {
  btn.onclick = async () => {
    const res = await fetch("/api/tool/connect", {method: "POST",
      headers: {"Content-Type": "application/json"},
      body: JSON.stringify({tool: btn.dataset.tool})});
    const data = await res.json();
    document.getElementById("tool-result").textContent = data.message;
    refreshState();
  };
});

// ---- v0.3 hands ----
async function handsCall(path, body) {
  const res = await fetch(path, {method: "POST",
    headers: {"Content-Type": "application/json"},
    body: JSON.stringify(body || {})});
  const data = await res.json();
  document.getElementById("hands-result").textContent = data.message;
  refreshState();
}
document.getElementById("hands-enable").onclick = () => {
  handsCall("/api/hands/enable",
    {confirm: document.getElementById("hands-confirm").value});
  document.getElementById("hands-confirm").value = "";
};
document.getElementById("hands-wiggle").onclick =
  () => handsCall("/api/hands/wiggle", {});
document.getElementById("hands-stop").onclick =
  () => handsCall("/api/hands/stop", {});

addBubble("FERRUM",
  "Ferrum Terminal v0.5 graphical UI. Permission lock is ON -- " +
  "I touch nothing without the owner's yes.\n" +
  "Try /task build a new game, then check the Inbox.", false);
refreshState();
</script>
</body>
</html>
"""


# ---------------------------------------------------------------- server
class Handler(BaseHTTPRequestHandler):
    server_version = "FerrumTerminal/0.5"

    def log_message(self, fmt, *args):
        pass  # keep PowerShell clean; audit log is the record

    def send_json(self, obj, status=200):
        body = json.dumps(obj, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def read_json(self):
        try:
            length = int(self.headers.get("Content-Length") or 0)
            raw = self.rfile.read(length) if length > 0 else b"{}"
            data = json.loads(raw.decode("utf-8", "replace"))
            return data if isinstance(data, dict) else {}
        except Exception:
            return {}

    def do_GET(self):
        if self.path in ("/", "/index.html"):
            body = PAGE.encode("utf-8")
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
        elif self.path == "/api/state":
            self.send_json({
                "tasks": load_tasks(),
                "permissions": load_permissions(),
                "model": MODEL,
                "brain_online": ollama_model_present(),
                "version": "0.5",
                "permission_lock": True,
                "hands_enabled": HANDS["enabled"],
                "owner_on": OWNER["on"],
                "policy_error": load_policy()[1],
                "usage": dict(USAGE),
                "tools": {k: {"name": v, "connected": False}
                          for k, v in TOOLS.items()},
            })
        else:
            self.send_json({"error": "not found"}, status=404)

    def do_POST(self):
        data = self.read_json()
        if self.path == "/api/chat":
            self.send_json({"reply": handle_chat(data.get("message", ""))})
        elif self.path == "/api/task":
            text = str(data.get("text", "")).strip()
            if not text:
                self.send_json({"ok": False, "message": "Task text is empty."})
                return
            tasks = load_tasks()
            tasks.append({"text": text, "done": False})
            ok = save_tasks(tasks)
            if ok:
                audit("ui:/task", True)
            self.send_json({"ok": ok,
                            "message": f"Saved to Inbox as task {len(tasks)}."})
        elif self.path == "/api/workspace":
            ok, message = request_workspace(
                str(data.get("folder", "")), str(data.get("confirm", "")))
            self.send_json({"ok": ok, "message": message})
        elif self.path == "/api/tool/connect":
            ok, message = connect_tool(str(data.get("tool", "")))
            self.send_json({"ok": ok, "message": message})
        elif self.path == "/api/hands/enable":
            ok, message = hands_enable(str(data.get("confirm", "")))
            self.send_json({"ok": ok, "message": message,
                            "hands_enabled": HANDS["enabled"]})
        elif self.path == "/api/hands/stop":
            ok, message = hands_stop()
            self.send_json({"ok": ok, "message": message,
                            "hands_enabled": HANDS["enabled"]})
        elif self.path == "/api/hands/wiggle":
            ok, message = hands_wiggle()
            self.send_json({"ok": ok, "message": message,
                            "hands_enabled": HANDS["enabled"]})
        elif self.path == "/api/owner/on":
            ok, message = owner_set(True, str(data.get("confirm", "")))
            self.send_json({"ok": ok, "message": message,
                            "owner_on": OWNER["on"],
                            "hands_enabled": HANDS["enabled"]})
        elif self.path == "/api/owner/off":
            ok, message = owner_set(False)
            self.send_json({"ok": ok, "message": message,
                            "owner_on": OWNER["on"],
                            "hands_enabled": HANDS["enabled"]})
        elif self.path == "/api/revoke":
            ok, message = revoke_workspace(data.get("index"))
            self.send_json({"ok": ok, "message": message})
        else:
            self.send_json({"error": "not found"}, status=404)


def main():
    parser = argparse.ArgumentParser(description="Ferrum Terminal v0.5 UI")
    parser.add_argument("--port", type=int, default=DEFAULT_PORT)
    parser.add_argument("--no-open", action="store_true",
                        help="do not open the browser automatically")
    args = parser.parse_args()

    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass

    # Loopback ONLY. This window exists on this computer, nowhere else.
    try:
        server = ThreadingHTTPServer(("127.0.0.1", args.port), Handler)
    except OSError as exc:
        print(f"Could not start Ferrum Terminal UI on port {args.port}: {exc}")
        print("That port is probably already in use -- is Ferrum Terminal "
              "already running? Close it, or start with a different port:")
        print(f"  py ferrum_ui.py --port {args.port + 1}")
        return 1

    USAGE["started_at"] = now_iso()
    url = f"http://127.0.0.1:{args.port}/"
    print("FERRUM TERMINAL v0.5 -- graphical UI")
    print("PERMISSION LOCK: ON -- owner yes required. Default deny.")
    print(f"Open in browser: {url}")
    print("Press Ctrl+C here to shut it down.")
    if not args.no_open:
        try:
            webbrowser.open(url)
        except Exception:
            print("Browser did not open by itself -- paste the link above.")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nBye.")
    finally:
        server.server_close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
