# agent-safety

A [Claude Code](https://claude.com/claude-code) skill that gives AI coding agents a short set of safety rules, and a script that enforces part of them through Claude Code's permission settings.

AI agents often run with the same access you have: your SSH keys, your `.env` files, your right to push. This skill narrows that down with one command per machine.

## What you get

**Working rules** that Claude follows and passes on to the agents it starts:

1. **Least access:** use only the files, tools and permissions the task needs.
2. **Review before push:** nothing is pushed until you approve it.
3. **No secrets:** keys, tokens and passwords are never opened without need, and never written to chat, commits or agent briefs.
4. **No production data:** work on test data or sanitised copies.

**Permission rules** that Claude Code applies itself:

| Action | Applies to |
|---|---|
| Denied | Reading `~/.ssh`, `~/.gnupg`, `~/.aws`, `~/.netrc`, `~/.pgpass`, `~/.git-credentials`, the GitHub CLI and Claude Code login files, and the Linux keyring folder |
| Denied | Reading `.env`, `.env.local`, `.env.production` and `*adminsdk*.json` (Firebase admin keys) in any folder |
| Asks first | `git push`, including the `git -C` and `git -c` forms |
| Asks first | Reading `~/.claude/secrets` |

## Requirements

- Claude Code
- Python 3 (standard library only)
- Git

Tested on Linux. It should also work on macOS and Windows, but that has not been tested.

## Install

```bash
git clone https://github.com/KareemN96/agent-safety.git ~/.claude/skills/agent-safety
cd ~/.claude/skills/agent-safety
python3 scripts/setup_permissions.py --check   # preview, changes nothing
python3 scripts/setup_permissions.py           # apply
```

Then restart any open Claude Code sessions.

Settings belong to one user on one machine, so repeat this for each. Run it as that user, without `sudo`.

## Use

In Claude Code, type `/agent-safety`, or ask Claude to set up the safety rules on this machine.

To be asked before Claude reads another folder where you keep tokens:

```bash
python3 scripts/setup_permissions.py --ask-read '~/.config/myproject/**'
```

The option can be repeated.

## What the script changes

It edits one file, `~/.claude/settings.json`:

- Existing settings, hooks and rules are kept; missing rules are added.
- The old file is saved next to it as `settings.json.bak-<date>-<time>`.
- Running it again adds nothing twice.
- If the file is not valid JSON, the script stops without changing it.

It makes no network requests.

## Update

```bash
cd ~/.claude/skills/agent-safety
git pull
python3 scripts/setup_permissions.py
```

An update adds new rules. It does not remove rules that an earlier version added.

## Remove

Delete the rules you no longer want from `permissions` in `~/.claude/settings.json`, or restore the backup. Then delete `~/.claude/skills/agent-safety`.

## Limits

This reduces accidents. It is not a security boundary.

- The rules cover Claude's own file reads and shell commands it can recognise, such as `cat`. A script that opens a file or runs `git push` itself can get past them.
- The working rules are instructions to the model, so nothing enforces them.
- The permission rules apply to Claude Code only, not to chats on claude.ai.

For stronger isolation, use Claude Code's sandbox, or run agents as a separate user or in a container without your credentials.

This is a personal project and is not affiliated with Anthropic.

## License

[MIT](LICENSE)
