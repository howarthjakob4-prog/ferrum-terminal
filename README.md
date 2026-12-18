# Ferrum Terminal

Ferrum's AI development terminal — a real computer terminal.
Clean-room, original Ferrum code and art. One Python file,
standard library only, runs in your own terminal window.

![Ferrum Terminal — the CLI terminal, gold shield banner, ferrum> prompt, /apex status and /help](cli-terminal.png)

> ⚠ Ferrum is not affiliated with or endorsed by OpenAI, Anthropic,
> xAI, Google, DeepSeek, Meta, or other model providers. Company and
> model names belong to their owners and are shown only to identify
> whose model you are selecting. Providers are identified by name
> only — no logos.

## Run it

```bash
python3 ferrum_terminal.py
```

On Windows PowerShell: `py ferrum_terminal.py`

That's it — no pip installs. You get the gold shield banner,
**PERMISSION LOCK: ON**, then it asks **"Which model do you want
to pick?"** — Ferrum Onyx/Rune/Talon/Flicker (local), Ferrum Apex
6.1 (private/locked, unselectable), and GPT/Claude/Muse/Grok/
Gemini/DeepSeek/GPT-OSS (bring your own key). Pick a number or
name, confirm `Use <model>? yes/no`, or press Enter to keep the
current model. `/models` reopens the picker, `/model` shows the
current one, and the prompt shows it too: `ferrum [Onyx]>`.
Only the selected model ID is saved (`ferrum_model.json`) — never
keys; provider keys are environment-only and never printed.
Key-needed models say so honestly instead of faking replies.

## This terminal (v0.4, text terminal only)

- **Banner + `ferrum>` prompt** — INBOX / WORKSPACES / PLAYGROUND /
  KNOWLEDGE / SETTINGS lines, open-task and approved-folder counts,
  current model name, all in the terminal window.
- **Permission lock, default deny** — no file access outside an
  approved workspace folder. Approving a folder takes an explicit
  typed `yes` in this terminal, and approves only that folder and
  files directly inside it; grants never widen. Browser
  history/cookies, AppData, `.ssh`, and credential/token/password
  files are always blocked, even inside a workspace. No browser
  access, no shell commands, no coding or changing project files.
  Every file access is audit-logged (path and allowed/denied only —
  never contents or secrets).
- **Chat** — replies come from a local Ollama model on your own
  computer (`127.0.0.1:11434`, model set by `FERRUM_MODEL`) when
  one is running. No local model = it says so plainly and turns
  your request into a task plan instead of faking a reply. No
  network except that optional localhost Ollama.
- **Roles** — `/roles` shows who decides what: Director (boss,
  shutdown command, final verdict), Owner (their computer, their
  on/off say), Operator (contained, audit log, kill switch).
- **`/apex status`** — Ferrum Apex 6.1 is Ferrum's own model,
  **private and locked**. Read-only status: no weights here, no
  model call, no network. `/apex unlock-test` is denied until
  scoring gates pass plus the director's verdict, and the attempt
  is audit-logged. `/apex shutdown` is the director's shutdown
  command, typed confirmation required.
- **Owner policy** — optional `ferrum_policy.json`; malformed
  policy fails closed. Pre-tool deny hooks are checked before
  actions.
- **`/usage`** — session messages/chars/token estimate, honestly
  labeled. No paid model connected = 0 billed.

## Commands (`/help`)

```text
/help                this list
/models              pick a model (number/name, then yes/no)
/model               show current model
/workspace <folder>  ask owner permission, then list files (read-only)
/read <file>         show first 200 lines -- approved workspace only
/permissions         list approved workspace folders
/revoke <n>          remove approval n
/plan <task>         numbered plan template for a task
/roles               who decides what: Director / Owner / Operator
/usage               session messages/chars/token estimate (0 billed)
/apex status         Ferrum Apex 6.1 status (read-only, no weights here)
/apex unlock-test    contained server test request (denied until gates+verdict)
/apex shutdown       the director's shutdown command (typed confirmation)
/inbox               list saved tasks
/task <text>         save a task to the Inbox
/done <n>            mark task n done
/quit                exit
```

## Models — new Ferrum models land here

**New Ferrum models will be added here** as they are built and pass
their gates. Ferrum Apex 6.1 sits private/locked inside until it
earns its unlock; weights never ship, never loose.

The model families from Spark Terminal — **GPT, Claude, Muse,
Grok, Gemini, DeepSeek, and GPT-OSS** — are in the boot picker
now, bring your own keys (BYOK). Provider chat wiring is next;
until then a selected provider model honestly says key needed
instead of faking a reply. Your key stays yours: environment-only,
never stored or printed here. Listing a model is not access;
hosted models need your own paid provider key.

## Containment

Models never escape Ferrum's service under any framing: no
self-copying, no outside running, no extraction, no key or prompt
leaking, no covert AI-to-AI scripts. Plain, monitored language
only. Kill session first, app shutdown last.

## Honest limits

- Early version (v0.4 text terminal): read-only by design — it
  lists and reads approved files, it does not code, run shell
  commands, or change project files.
- Chat needs a local Ollama model on your computer; without one
  it plans instead of replying. No paid model is connected in
  this build.
- Usage numbers are estimates, not bills.
- Clean-room: ideas studied from other terminals' public
  changelogs; no code, text, assets, icons, or UI copied from
  Google Antigravity, OpenAI, or any other product.

See `CHANGELOG.md` — every change names the boundary it protects.
