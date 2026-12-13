# agent-safety

A Claude Code skill with safety rules for AI agents, and a script that adds matching permission rules to Claude Code settings.

## Install

Linux or macOS, with `git`, Python 3 and access to this private repository:

```bash
git clone https://github.com/KareemN96/agent-safety.git ~/.claude/skills/agent-safety
python3 ~/.claude/skills/agent-safety/scripts/setup_permissions.py --check   # preview
python3 ~/.claude/skills/agent-safety/scripts/setup_permissions.py           # apply
```

Run it once per machine and per operating system user, without sudo. Then restart open Claude Code sessions. In Claude Code, `/agent-safety` runs the same setup.

## Update

```bash
git -C ~/.claude/skills/agent-safety pull
python3 ~/.claude/skills/agent-safety/scripts/setup_permissions.py
```

## What it adds

- **Denied:** reading SSH, GPG and AWS keys, saved logins, `.env` files and Firebase admin keys.
- **Asks first:** every `git push`, and reading `~/.claude/secrets`.

Existing settings are kept and backed up. The rules stop direct reads and plain commands; a script that opens a file itself can get past them.
