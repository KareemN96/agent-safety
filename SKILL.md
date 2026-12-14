---
name: agent-safety
description: Safety rules for AI agents and a script that enforces them in Claude Code settings on this machine. Use when the user asks to set up, check, audit or copy their safety rules on a computer or Linux user, says "agent safety" or "قواعد الأمان", or when briefing subagents on a project that holds secrets or production data.
---

# Agent safety

Two parts: working rules to follow, and settings that enforce some of them.

## Working rules

These apply to you and to every agent you start. Put them in each agent brief.

1. **Least access.** Use only the files, tools and permissions the task needs. Surveys and reviews are read-only.
2. **Review before push.** Check the work, then get the user's approval before anything is pushed.
3. **No secrets.** Do not open, print or copy keys, tokens or passwords unless the task needs it. Never write them in chat, memory, commits or agent briefs.
4. **No production data.** Work on test data or sanitised copies. If a task truly needs production, stop and ask first.

If a task needs wider access, say what and why, and wait for approval. If a permission rule blocks something, do not get around it with another tool or a script; tell the user.

## Set up a machine

Settings belong to one operating system user on one machine, so run this once for each.

1. Preview, which changes nothing:
   `python3 <skill folder>/scripts/setup_permissions.py --check`
2. Tell the user what will be added. If they asked for the setup, apply it:
   `python3 <skill folder>/scripts/setup_permissions.py`
3. If they keep tokens in another folder, add it as "ask first":
   `--ask-read '~/.config/myproject/**'` (repeatable)
4. Show the script's output, and suggest restarting open Claude Code sessions.

It adds permission rules, a hook that blocks a commit or push containing a secret, and turns off bypass permissions mode.

`--sandbox` also turns on the Claude Code sandbox. Use it only if the user asks for it, and say first that it can break local databases and other tools that need sockets or the network. It hides `.env` files from scripts in the home folder only: for a project elsewhere, add `--hide-in <project folder>` (repeatable).

On Windows use `python` if `python3` is missing. Run it as the user being set up, never with sudo. For another user's account, give the user the command to run there instead of working around file permissions.

The script merges into `~/.claude/settings.json`, keeps existing settings and hooks, makes a backup first, and can be run again safely.

## Audit a project

When the user asks for an audit, or after setting up a machine, run:

`python3 <skill folder>/scripts/audit_permissions.py <project folder>`

It is read-only and lists allow rules that are too wide, in the project and user settings. Explain the `HIGH` ones first. Do not edit the settings until the user approves the exact rules to remove. If a command is needed often, suggest allowing that exact command without `*`.

## Limits to tell the user

- The settings apply to Claude Code only, not to chats on claude.ai. There, only the working rules apply.
- They stop direct reads and plain commands such as `cat`. Without the sandbox, a script that opens a file itself can get past them. With it, `.env` files outside the home folder stay readable unless their folder was named with `--hide-in`. A script that runs a push itself gets past the push rule and the secret check.
- The secret check knows common formats only. If it blocks something, tell the user the file and line, never the value, and do not work around it.
