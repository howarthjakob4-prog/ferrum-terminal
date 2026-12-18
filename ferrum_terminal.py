#!/usr/bin/env python3
"""
FERRUM TERMINAL v0.4 -- USAGE + WORKSPACE TRUST + OWNER POLICY
Roles (Ferrum, 2026-12-16): Director: boss/shutdown/final verdict; Owner: their computer, on/off say; The operator runs
weighted models contained, audit, kill switch. Weights never loose.
Ferrum's clean-room AI dev terminal. Original Ferrum code, layout, and art.
Inspired only by the general concept of an agent-manager sidebar
(Inbox / Workspaces / Playground / Knowledge / Settings) -- no code,
assets, or UI copied from Google Antigravity or any other product.

Single file, Python standard library only. No pip installs needed.
Runs in Windows PowerShell 5.1 with:  py ferrum_terminal.py

Permission rules (Ferrum, 2026-12-16 -- the owner's computer, the owner's
permission):
- DEFAULT DENY: no file access outside an approved workspace folder.
- Approving a folder requires an explicit typed "yes" in this terminal.
- Browser profiles/history/cookies, AppData, .ssh, and credential /
  token / password files are ALWAYS blocked, even inside a workspace.
- No browser access at all. No shell execution. No coding/changing
  project files. Confirm-before-change is the rule for any future v1.
- No network except optional localhost Ollama (127.0.0.1:11434).
- Only writes: its own ferrum_inbox.json, ferrum_permissions.json,
  and ferrum_audit.log beside this script. Audit log holds timestamps,
  commands, allowed/denied, and paths -- never file contents/secrets.
- No API keys in code, ever.
"""

import json
import os
import re
import sys
import urllib.error
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

# ---------------------------------------------------------------- colors
GOLD = "\033[93m"
GOLD_DIM = "\033[33m"
WHITE = "\033[97m"
GRAY = "\033[90m"
GREEN = "\033[92m"
RED = "\033[91m"
RESET = "\033[0m"
BOLD = "\033[1m"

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
MODEL_FILE = SCRIPT_DIR / "ferrum_model.json"

# Model picker. Ferrum models run local (Ollama); provider families are
# BYOK and key-needed -- listing is not access. Keys are env-only
# (OPENAI_API_KEY, ANTHROPIC_API_KEY, META_API_KEY, XAI_API_KEY,
# GEMINI_API_KEY, DEEPSEEK_API_KEY), never stored or printed here.
# Only the selected model ID is persisted, in ferrum_model.json.
MODELS = [
    {"id": "onyx", "name": "Onyx", "kind": "ferrum",
     "note": "Ferrum model, local"},
    {"id": "rune", "name": "Rune", "kind": "ferrum",
     "note": "Ferrum model, local"},
    {"id": "talon", "name": "Talon", "kind": "ferrum",
     "note": "Ferrum model, local"},
    {"id": "flicker", "name": "Flicker", "kind": "ferrum",
     "note": "Ferrum mascot model, local"},
    {"id": "ferrum-apex-6.1", "name": "Ferrum Apex 6.1",
     "kind": "locked", "note": "PRIVATE / LOCKED -- unselectable"},
    {"id": "gpt", "name": "GPT (OpenAI)", "kind": "byok",
     "env": "OPENAI_API_KEY", "note": "bring your own key"},
    {"id": "claude", "name": "Claude (Anthropic)", "kind": "byok",
     "env": "ANTHROPIC_API_KEY", "note": "bring your own key"},
    {"id": "muse", "name": "Muse (Meta)", "kind": "byok",
     "env": "META_API_KEY", "note": "bring your own key"},
    {"id": "grok", "name": "Grok (xAI)", "kind": "byok",
     "env": "XAI_API_KEY", "note": "bring your own key"},
    {"id": "gemini", "name": "Gemini (Google)", "kind": "byok",
     "env": "GEMINI_API_KEY", "note": "bring your own key"},
    {"id": "deepseek", "name": "DeepSeek", "kind": "byok",
     "env": "DEEPSEEK_API_KEY", "note": "bring your own key"},
    {"id": "gpt-oss", "name": "GPT-OSS", "kind": "byok",
     "env": "OPENAI_API_KEY", "note": "bring your own key / local"},
]
CURRENT = {"model": None}


def load_current_model():
    try:
        data = json.loads(MODEL_FILE.read_text(encoding="utf-8"))
        mid = data.get("model")
        for m in MODELS:
            if m["id"] == mid and m["kind"] != "locked":
                return m
    except Exception:
        pass
    return MODELS[0]


def save_current_model(model):
    try:
        MODEL_FILE.write_text(json.dumps({"model": model["id"]}),
                              encoding="utf-8")
    except Exception:
        pass


def pick_model():
    """Boot / /models picker. Pick number or name, Enter keeps
    current, then explicit yes/no confirmation."""
    current = CURRENT["model"] or load_current_model()
    print(f"\n{WHITE}{BOLD}Which model do you want to pick?{RESET}")
    for i, m in enumerate(MODELS, 1):
        mark = f" {GREEN}(current){RESET}" if m["id"] == current["id"] else ""
        lock = f" {RED}[LOCKED]{RESET}" if m["kind"] == "locked" else ""
        print(f"  {GOLD}{i:2}{RESET}. {m['name']}{lock}  "
              f"{GRAY}{m['note']}{RESET}{mark}")
    print(f"{GRAY}Type a number or name, or press Enter to keep "
          f"{current['name']}.{RESET}")
    try:
        choice = input(f"{GOLD}model>{RESET} ").strip().lower()
    except (EOFError, KeyboardInterrupt):
        choice = ""
    if not choice:
        CURRENT["model"] = current
        print(f"{GREEN}Keeping {current['name']}.{RESET}")
        return current
    picked = None
    if choice.isdigit() and 1 <= int(choice) <= len(MODELS):
        picked = MODELS[int(choice) - 1]
    else:
        for m in MODELS:
            if choice in (m["id"], m["name"].lower()):
                picked = m
                break
    if picked is None:
        print(f"{RED}No model matches '{choice}'. "
              f"Keeping {current['name']}. /models reopens the picker.{RESET}")
        CURRENT["model"] = current
        return current
    if picked["kind"] == "locked":
        audit("/models", False, "apex-locked")
        print(f"{RED}Ferrum Apex 6.1 is private and locked -- "
              f"unselectable until r12 scoring gates pass and the "
              f"director's verdict. Weights never ship. "
              f"Keeping {current['name']}.{RESET}")
        CURRENT["model"] = current
        return current
    try:
        answer = input(f"{GOLD}Use {picked['name']}? yes/no>{RESET} "
                       ).strip().lower()
    except (EOFError, KeyboardInterrupt):
        answer = ""
    if answer != "yes":
        print(f"{GRAY}No -- keeping {current['name']}.{RESET}")
        CURRENT["model"] = current
        return current
    CURRENT["model"] = picked
    save_current_model(picked)
    audit("/models", True, picked["id"])
    print(f"{GREEN}Model set: {picked['name']}.{RESET}")
    if picked["kind"] == "byok":
        print(f"{GRAY}Key needed: set {picked['env']} in your "
              f"environment. Listing is not access; chat stays "
              f"honest until a key is wired.{RESET}")
    return picked

# Paths that are always blocked, approved workspace or not.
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


def setup_console():
    """UTF-8 output + ANSI colors on Windows PowerShell 5.1."""
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
        sys.stdin.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass
    if os.name == "nt":
        try:
            import ctypes

            kernel32 = ctypes.windll.kernel32
            handle = kernel32.GetStdHandle(-11)  # STD_OUTPUT_HANDLE
            mode = ctypes.c_uint32()
            if kernel32.GetConsoleMode(handle, ctypes.byref(mode)):
                kernel32.SetConsoleMode(handle, mode.value | 0x0004)
        except Exception:
            pass


def now_iso():
    return datetime.now(timezone.utc).astimezone().isoformat(timespec="seconds")


def audit(command, allowed, path=""):
    """Append one audit line. Never logs file contents or secrets."""
    try:
        with AUDIT_FILE.open("a", encoding="utf-8") as fh:
            fh.write(
                f"{now_iso()}  {'ALLOWED' if allowed else 'DENIED '}  "
                f"{command}  {path}\n"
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
    except Exception as exc:
        print(f"{RED}Could not save inbox: {exc}{RESET}")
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
    except Exception as exc:
        print(f"{RED}Could not save permissions: {exc}{RESET}")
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
    """Grant scope: the approved folder itself + files directly
    inside it. Never widens to parent, siblings, or subfolders."""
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


def check_access(command, path, perms):
    """Gate every file touch. Returns True only if allowed."""
    reason = policy_deny_reason(command, path)
    if reason:
        audit(command, False, str(path))
        print(f"{RED}{reason}{RESET}")
        return False
    if is_sensitive(path):
        audit(command, False, str(path))
        print(f"{RED}BLOCKED: that is a browser/system/credential path. "
              f"Ferrum Terminal never touches those.{RESET}")
        return False
    if not is_approved(path, perms):
        audit(command, False, str(path))
        print(f"{RED}DENIED: not inside an approved workspace. "
              f"Owner permission required -- approve the folder first "
              f"with /workspace <folder>.{RESET}")
        return False
    audit(command, True, str(path))
    return True


# ---------------------------------------------------------------- brain
def ollama_reply(prompt):
    """Try local Ollama. Return reply text, or None if not reachable."""
    try:
        with urllib.request.urlopen(OLLAMA_URL + "/api/tags", timeout=2) as resp:
            tags = json.loads(resp.read().decode("utf-8", "replace"))
        names = [m.get("name", "") for m in tags.get("models", [])]
        if not any(n == MODEL or n.startswith(MODEL + ":") for n in names):
            return None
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
        "  1. Look first -- read the project/files before changing anything.",
        "  2. Say the plan out loud and get the director's yes.",
        "  3. Make the smallest change that proves the idea.",
        "  4. Test it (Play / run) and screenshot the result.",
        "  5. Fix what the screenshot shows. Repeat.",
        "  6. Save to GitHub so the work survives any computer.",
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


# ---------------------------------------------------------------- screens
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


def banner(tasks, perms):
    open_count = sum(1 for t in tasks if not t.get("done"))
    print()
    print(f"{GOLD}{BOLD}        /\\        {RESET}")
    print(f"{GOLD}{BOLD}       /  \\       {RESET}  {WHITE}{BOLD}FERRUM TERMINAL v0.4{RESET}")
    print(f"{GOLD}{BOLD}      | /\\ |      {RESET}  {GRAY}Ferrum's AI dev terminal -- clean-room build{RESET}")
    print(f"{GOLD}{BOLD}      | \\/ |      {RESET}  {RED}{BOLD}PERMISSION LOCK: ON -- owner yes required{RESET}")
    print(f"{GOLD}{BOLD}       \\  /       {RESET}  {GRAY}Read-only. No browser. No coding without permission.{RESET}")
    print(f"{GOLD}{BOLD}        \\/        {RESET}")
    print(f"{GOLD_DIM}" + "-" * 64 + RESET)
    print(f"{WHITE}{BOLD}  INBOX{RESET}        {GRAY}{open_count} open task(s)   /inbox  /task <text>  /done <n>{RESET}")
    print(f"{WHITE}{BOLD}  WORKSPACES{RESET}   {GRAY}{len(perms)} approved   /workspace <folder>  /read <file>  /permissions{RESET}")
    print(f"{WHITE}{BOLD}  PLAYGROUND{RESET}   {GRAY}chat, /plan <task>, /roles, /usage, /apex status{RESET}")
    print(f"{WHITE}{BOLD}  KNOWLEDGE{RESET}    {GRAY}/help for every command{RESET}")
    cur = CURRENT["model"]["name"] if CURRENT["model"] else "not picked yet"
    print(f"{WHITE}{BOLD}  SETTINGS{RESET}     {GRAY}model: {cur}   /models pick   /model current   /revoke <n>   /quit{RESET}")
    print(f"{GOLD_DIM}" + "-" * 64 + RESET)
    print(f"{GRAY}Type a message, or a /command. /help lists them all.{RESET}")


def show_help():
    print(f"""
{WHITE}{BOLD}Commands{RESET}
  {GOLD}/help{RESET}                this list
  {GOLD}/models{RESET}              pick a model (number/name, then yes/no)
  {GOLD}/model{RESET}               show current model
  {GOLD}/workspace <folder>{RESET}  ask owner permission, then list files (read-only)
  {GOLD}/read <file>{RESET}         show first 200 lines -- approved workspace only
  {GOLD}/permissions{RESET}         list approved workspace folders
  {GOLD}/revoke <n>{RESET}          remove approval n
  {GOLD}/plan <task>{RESET}         numbered plan template for a task
  {GOLD}/roles{RESET}               who decides what: Director / Owner / Operator
  {GOLD}/usage{RESET}               session messages/chars/token estimate (0 billed)
  {GOLD}/apex status{RESET}         Ferrum Apex 6.1 status (read-only, no weights here)
  {GOLD}/apex unlock-test{RESET}    contained server test request (denied until gates+verdict)
  {GOLD}/apex shutdown{RESET}       the director's shutdown command (typed confirmation)
  {GOLD}/inbox{RESET}               list saved tasks
  {GOLD}/task <text>{RESET}         save a task to the Inbox
  {GOLD}/done <n>{RESET}            mark task n done
  {GOLD}/quit{RESET}                exit
{RED}{BOLD}PERMISSION LOCK: ON.{RESET} Default deny outside approved folders.
Browser history/cookies, AppData, .ssh, credential/token/password
files are always blocked. No browser access, no shell commands, no
coding or changing project files. Confirm-before-change is the rule
for any future version. Every file access is audit-logged (path and
allowed/denied only -- never contents).""")


def show_inbox(tasks):
    if not tasks:
        print(f"{GRAY}Inbox is empty. Save one with /task <text>.{RESET}")
        return
    for i, t in enumerate(tasks, 1):
        mark = f"{GREEN}[done]{RESET}" if t.get("done") else f"{GOLD}[open]{RESET}"
        print(f"  {i}. {mark} {t['text']}")


def show_permissions(perms):
    if not perms:
        print(f"{GRAY}No approved workspaces. File access is fully locked. "
              f"Approve one with /workspace <folder>.{RESET}")
        return
    for i, entry in enumerate(perms, 1):
        print(f"  {i}. {entry['folder']}  {GRAY}(approved {entry.get('approved_at', '?')}){RESET}")
        print(f"     {GRAY}scope: this folder + files directly inside only; "
              f"parent/subfolders NOT approved (grant never widens){RESET}")


def cmd_workspace(arg, perms):
    if not arg:
        print(f"{RED}Usage: /workspace <folder>{RESET}")
        return perms
    folder = Path(arg).expanduser()
    try:
        folder = folder.resolve()
    except Exception:
        pass
    if is_sensitive(folder):
        audit("/workspace", False, str(folder))
        print(f"{RED}BLOCKED: browser/system folders can never be a workspace.{RESET}")
        return perms
    reason = policy_deny_reason("/workspace", folder)
    if reason:
        audit("/workspace", False, str(folder))
        print(f"{RED}{reason}{RESET}")
        return perms
    if not folder.is_dir():
        print(f"{RED}Not a folder: {folder}{RESET}")
        return perms
    if not is_approved(folder, perms):
        print(f"{GOLD}{BOLD}WORKSPACE TRUST -- PERMISSION REQUEST{RESET}")
        print(f"  Ferrum Terminal wants read-only access to:")
        print(f"  {WHITE}{folder}{RESET}")
        print(f"  {trust_scope_text(folder)}")
        print(f"  Declining is safe: nothing is read, nothing changes.")
        print(f"  Owner permission? Type {GREEN}yes{RESET} to approve, "
              f"anything else denies.")
        try:
            answer = input(f"{GOLD}permission>{RESET} ").strip().lower()
        except (EOFError, KeyboardInterrupt):
            answer = ""
        if answer != "yes":
            audit("/workspace", False, str(folder))
            print(f"{RED}DENIED by owner. Nothing was read.{RESET}")
            return perms
        perms.append({"folder": str(folder), "approved_at": now_iso(),
                      "scope": "folder-and-direct-files-only",
                      "trust": "owner-typed-yes",
                      "grants_never_widen": True})
        save_permissions(perms)
        print(f"{GREEN}Approved. Revoke anytime with /permissions then /revoke <n>.{RESET}")
    if not check_access("/workspace", folder, perms):
        return perms
    print(f"{WHITE}{BOLD}{folder}{RESET}")
    try:
        entries = sorted(folder.iterdir(), key=lambda p: (p.is_file(), p.name.lower()))
    except Exception as exc:
        print(f"{RED}Could not list folder: {exc}{RESET}")
        return perms
    if not entries:
        print(f"  {GRAY}(empty){RESET}")
    for p in entries[:100]:
        kind = "     " if p.is_file() else f"{GOLD}[dir]{RESET}"
        print(f"  {kind} {p.name}")
    if len(entries) > 100:
        print(f"  {GRAY}... and {len(entries) - 100} more{RESET}")
    return perms


def cmd_read(arg, perms):
    if not arg:
        print(f"{RED}Usage: /read <file>{RESET}")
        return
    path = Path(arg).expanduser()
    try:
        path = path.resolve()
    except Exception:
        pass
    if not check_access("/read", path, perms):
        return
    if not path.is_file():
        print(f"{RED}Not a file: {path}{RESET}")
        return
    try:
        lines = path.read_text(encoding="utf-8", errors="replace").splitlines()
    except Exception as exc:
        print(f"{RED}Could not read file: {exc}{RESET}")
        return
    print(f"{WHITE}{BOLD}{path}{RESET} {GRAY}({len(lines)} lines, showing first 200){RESET}")
    for i, line in enumerate(lines[:200], 1):
        print(f"{GRAY}{i:4}{RESET} {line}")


# ---------------------------------------------------------------- main
def main():
    setup_console()
    tasks = load_tasks()
    perms = load_permissions()
    USAGE["started_at"] = now_iso()
    CURRENT["model"] = load_current_model()
    banner(tasks, perms)
    pick_model()

    while True:
        try:
            cur = CURRENT["model"]["name"] if CURRENT["model"] else "?"
            raw = input(f"\n{GOLD}ferrum [{cur}]>{RESET} ")
        except (EOFError, KeyboardInterrupt):
            print(f"\n{GRAY}Bye.{RESET}")
            break

        text = raw.strip()
        if not text:
            continue
        USAGE["messages"] += 1
        USAGE["chars_in"] += len(text)

        if text.startswith("/"):
            parts = text.split(None, 1)
            cmd = parts[0].lower()
            arg = parts[1].strip() if len(parts) > 1 else ""

            if cmd not in ("/quit", "/exit", "/help", "/usage",
                           "/permissions", "/revoke"):
                reason = policy_deny_reason(cmd)
                if reason:
                    audit(cmd, False, "owner-policy")
                    print(f"{RED}{reason}{RESET}")
                    continue
            if cmd == "/usage":
                audit("/usage", True)
                print(usage_text())
            elif cmd in ("/quit", "/exit"):
                print(f"{GRAY}Bye. Inbox + permissions saved beside the script.{RESET}")
                break
            elif cmd == "/help":
                show_help()
            elif cmd == "/models":
                pick_model()
            elif cmd == "/model":
                cur = CURRENT["model"] or load_current_model()
                print(f"Current model: {cur['name']} ({cur['note']})")
                if cur["kind"] == "byok":
                    print(f"{GRAY}Key needed: {cur['env']} env var. "
                          f"Listing is not access.{RESET}")
            elif cmd == "/workspace":
                perms = cmd_workspace(arg, perms)
            elif cmd == "/read":
                cmd_read(arg, perms)
            elif cmd == "/permissions":
                show_permissions(perms)
            elif cmd == "/revoke":
                try:
                    n = int(arg)
                    removed = perms.pop(n - 1)
                    save_permissions(perms)
                    audit("/revoke", True, removed["folder"])
                    print(f"{GREEN}Revoked: {removed['folder']}{RESET}")
                except (ValueError, IndexError):
                    print(f"{RED}Usage: /revoke <number from /permissions>{RESET}")
            elif cmd == "/roles":
                audit("/roles", True)
                print(roles_text())
            elif cmd == "/apex":
                sub = arg.lower()
                if sub in ("", "status"):
                    print(apex_status())
                elif sub == "unlock-test":
                    print(apex_unlock_test())
                elif sub == "shutdown":
                    print(f"{RED}{BOLD}APEX SHUTDOWN -- the director's command.{RESET}")
                    print("Type shutdown to confirm, anything else cancels.")
                    try:
                        confirm = input(f"{GOLD}confirm>{RESET} ").strip().lower()
                    except (EOFError, KeyboardInterrupt):
                        confirm = ""
                    if confirm != "shutdown":
                        audit("/apex shutdown", False, "not-confirmed")
                        print(f"{RED}Cancelled. Nothing was shut down.{RESET}")
                    else:
                        tasks.append({
                            "text": "Apex shutdown requested by director",
                            "done": False})
                        save_tasks(tasks)
                        audit("/apex shutdown", True, "kill-switch-order")
                        print("Shutdown request logged in audit + Inbox. "
                              "Apex is not live yet, so nothing was "
                              "running to stop -- the kill-switch order "
                              "is recorded and stands.")
                else:
                    print(f"{RED}Usage: /apex status | /apex unlock-test "
                          f"| /apex shutdown{RESET}")
            elif cmd == "/plan":
                if arg:
                    print("\n".join(plan_template(arg)))
                else:
                    print(f"{RED}Usage: /plan <task>{RESET}")
            elif cmd == "/inbox":
                show_inbox(tasks)
            elif cmd == "/task":
                if arg:
                    tasks.append({"text": arg, "done": False})
                    if save_tasks(tasks):
                        print(f"{GREEN}Saved to Inbox as task {len(tasks)}.{RESET}")
                else:
                    print(f"{RED}Usage: /task <text>{RESET}")
            elif cmd == "/done":
                try:
                    n = int(arg)
                    tasks[n - 1]["done"] = True
                    save_tasks(tasks)
                    print(f"{GREEN}Task {n} done: {tasks[n - 1]['text']}{RESET}")
                except (ValueError, IndexError):
                    print(f"{RED}Usage: /done <task number from /inbox>{RESET}")
            else:
                print(f"{RED}Unknown command {cmd}. /help lists them all.{RESET}")
            continue

        cur = CURRENT["model"]
        if cur and cur["kind"] == "byok":
            reply = (f"{cur['name']} is selected but not wired yet -- "
                     f"key needed ({cur['env']}). I won't fake a reply. "
                     f"Pick a Ferrum model with /models for local chat, "
                     f"or set your key when provider wiring lands.")
            USAGE["chars_out"] += len(reply)
            print(f"\n{WHITE}{BOLD}Ferrum:{RESET} {reply}")
            continue
        reply = ollama_reply(text)
        if reply is None:
            reply = offline_reply(text)
        USAGE["chars_out"] += len(reply)
        print(f"\n{WHITE}{BOLD}Ferrum:{RESET} {reply}")


if __name__ == "__main__":
    main()
