# Ferrum Terminal Changelog

Every change names the boundary it protects. Clean-room Ferrum
code only — ideas studied from other terminals' public changelogs,
no code, text, or assets copied.

## Boot model picker — 2026-12-17
- On boot the terminal asks "Which model do you want to pick?"
  Ferrum Onyx/Rune/Talon/Flicker local, Apex private/locked
  unselectable, GPT/Claude/Muse/Grok/Gemini/DeepSeek/GPT-OSS
  BYOK key-needed. Pick number/name, explicit yes/no confirm,
  Enter keeps current. `/models` reopens, `/model` shows current,
  prompt shows current. Boundary: only model ID persisted, keys
  env-only never stored/printed, no fake provider replies.

## Text terminal only — 2026-12-17
- Public repo now shows the CLI/computer terminal only: real
  terminal screenshot at the top of the README, features and
  commands for `ferrum_terminal.py` only, graphical UI file
  removed from this repo. Boundary: what people see is the
  terminal that actually runs — no window-version claims.

## UI v0.5 / text v0.4 — 2026-12-17
- `/usage` session panel (messages, chars, ~token estimate).
  Boundary: honest accounting — no paid model connected means
  0 billed, estimate labeled an estimate, never a fake bill.
- Workspace trust scope: a typed yes approves ONLY that folder
  and files directly inside it. Boundary: grants never widen —
  parent, sibling, and subfolders each need their own owner yes;
  `/permissions` shows the scope on every grant.
- Owner policy file `ferrum_policy.json` (optional), fail-closed:
  if present but malformed, new workspace approvals and Hands
  are denied until fixed. Boundary: a broken policy never
  silently becomes "allow everything."
- Pre-tool deny hooks: policy `denied_path_patterns` and
  `denied_commands` are checked before read / workspace /
  hands actions, audit-logged DENIED. Boundary: the owner's
  deny list beats any request, including Ferrum's own.
- Fixed owner-switch buttons in the UI (handlers were nested
  inside the composer submit). Boundary: the owner's on/off
  say must work the first time he taps it.

## UI v0.4 / text v0.3 — 2026-12-16
- Roles panel + `/roles`: Director: boss/shutdown/final verdict,
  the owner on/off, contained operator.
  Boundary: weights never loose; no unlock on the owner's side.
- Owner switch default OFF, typed yes ON, instant OFF (also
  disables Hands). Boundary: the owner's computer, his say.
- `/apex unlock-test` denied until gates + director verdict,
  attempt audit-logged. Boundary: containment before convenience.
- `/apex shutdown` typed confirmation, recorded in audit+Inbox.
  Boundary: kill-switch order is explicit and on the record.

## UI v0.3 — 2026-12-16
- Voice in/out via browser speech, original shield icons,
  disclosure that Ferrum code sends no audio anywhere.
  Boundary: no hidden audio exfiltration.
- Tools cards (Blender/Roblox/UE5) not connected; Connect
  saves a plan only. Boundary: nothing launches unapproved.
- Hands OFF by default, owner typed yes, session only, big
  STOP, test wiggle only. Boundary: mouse control is opt-in,
  revocable instantly, fully audit-logged.

## UI v0.2.1 / v0.2 — 2026-12-16
- Graphical UI on 127.0.0.1 only. Boundary: the window exists
  on this computer, nowhere else.
- `/apex status` read-only. Boundary: status without weights,
  network, or a model call on the owner's computer.

## v0.1 / v0 — 2026-12-16
- Permission lock: default deny, typed-yes workspace approval,
  browser/AppData/.ssh/credential paths always blocked, audit
  log without contents/secrets. Boundary: the owner's
  permission before Ferrum touches anything.
