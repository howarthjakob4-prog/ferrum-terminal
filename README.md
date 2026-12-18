# Ferrum Terminal

Ferrum's AI development terminal — clean-room, original Ferrum code,
layout, and art. Python standard library only, runs on your own
computer, binds `127.0.0.1` only.

> ⚠ Ferrum is not affiliated with or endorsed by OpenAI, Anthropic,
> xAI, Google, DeepSeek, Meta, or other model providers. Company and
> model names belong to their owners and are shown only to identify
> whose model you are selecting. Providers are identified by name
> only — no logos.

## Run it

```bash
python3 ferrum_ui.py        # graphical UI v0.5 (local web window)
python3 ferrum_terminal.py  # text terminal v0.4
```

On Windows: `py ferrum_ui.py`

## What it does today (v0.5 UI / v0.4 text)

- **Roles** — Director (boss, shutdown command, final verdict),
  Owner (their computer, their on/off say — owner switch starts OFF,
  typed `yes` to turn ON, instant OFF), Operator (contained,
  audit log, kill switch). `/roles` shows it plainly.
- **Voice** — shield-mic input and spoken replies via your browser's
  speech features. Ferrum code sends no audio anywhere; recognition
  may be processed by your browser's speech service, stated in the UI.
- **Hands OFF by default** — mouse control is opt-in, owner typed
  `yes`, session only, big STOP, fully audit-logged.
- **Workspace trust** — approving a folder approves only that folder
  and files directly inside it. Grants never widen. Credential,
  token, password, browser, and `.ssh` paths are always blocked.
- **Owner policy** — optional `ferrum_policy.json`; malformed policy
  fails closed. Pre-tool deny hooks checked before actions.
- **`/usage`** — session messages/chars/token estimate, honestly
  labeled. No paid model connected = 0 billed.
- **`/apex status`** — Ferrum Apex 6.1 is Ferrum's own model,
  **private and locked**. Weights never ship, never loose. Unlock
  requires scoring gates plus the director's verdict; currently
  denied, attempts audit-logged.
- **Tools panel** — Blender / Roblox Studio / Unreal Engine 5 cards,
  honestly **not connected**; Connect saves a plan only, launches
  nothing.

## Models — new Ferrum models land here

**New Ferrum models will be added here** as they are built and pass
their gates. Ferrum Apex 6.1 sits private/locked inside until it
earns its unlock.

**Coming to Ferrum Terminal too** (roadmap — not wired in this
version yet): the model families from Spark Terminal — **GPT,
Claude, Muse, Grok, Gemini, DeepSeek, and GPT-OSS** — bring your
own keys (BYOK). Your key stays yours: encrypted, owner-only, only
ever spends for you. Listing a model is not access; hosted models
need your own paid provider key.

## Containment

Models never escape Ferrum's service under any framing: no
self-copying, no outside running, no extraction, no key or prompt
leaking, no covert AI-to-AI scripts. Plain, monitored language
only. Kill session first, app shutdown last.

## Honest limits

- Early version (v0.5): no paid model is connected in this build,
  tools are not connected, Hands is a guarded test wiggle.
- Usage numbers are estimates, not bills.
- Clean-room: ideas studied from other terminals' public
  changelogs; no code, text, assets, icons, or UI copied from
  Google Antigravity, OpenAI, or any other product.

See `CHANGELOG.md` — every change names the boundary it protects.
