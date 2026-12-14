# agent-safety

A [Claude Code](https://claude.com/claude-code) skill that gives AI coding agents a short set of safety rules, and a script that enforces part of them through Claude Code's permission settings.

AI agents often run with the same access you have: your SSH keys, your `.env` files, your right to push. This skill narrows that down with one command per machine.

## What you get

**Working rules** that Claude follows and passes on to the agents it starts:

1. **Least access:** use only the files, tools and permissions the task needs.
2. **Review before push:** nothing is pushed until you approve it.
3. **No secrets:** keys, tokens and passwords are never opened without need, and never written to chat, commits or agent briefs.
4. **No production data:** work on test data or sanitised copies.

**Protections** that Claude Code applies itself:

| Action | Applies to |
|---|---|
| Denied | Reading `~/.ssh`, `~/.gnupg`, `~/.aws`, `~/.netrc`, `~/.pgpass`, `~/.git-credentials`, the GitHub CLI and Claude Code login files, and the Linux keyring folder |
| Denied | Reading `.env`, `.env.local`, `.env.production` and `*adminsdk*.json` (Firebase admin keys) in any folder |
| Asks first | `git push`, including the `git -C` and `git -c` forms |
| Asks first | Reading `~/.claude/secrets` |
| Asks first | `rm -r`, `git reset --hard`, `git clean`, `dropdb`, `gh repo delete`, `gh repo edit`, `gh pr merge` |
| Blocked | Staging, committing or pushing a secret, such as a private key, a GitHub or AWS key, or a `.env` file |
| Turned off | Bypass permissions mode, which runs Claude without approvals |
| Optional | The Claude Code sandbox, with `--sandbox` |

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

### Secret check

A hook looks at what is about to be committed or pushed. It reports the file, the line and the kind of secret, never the value. For a false alarm, run the git command yourself in a terminal; the hook only checks Claude.

### Sandbox

```bash
python3 scripts/setup_permissions.py --sandbox
```

The permission rules look at the command Claude runs. They stop `cat .env`, but not a script that opens `.env` itself. The sandbox isolates shell commands at the operating system level, so it can stop the script too.

Turning on `sandbox.enabled` alone is not enough: in our tests a script could still read `.env` files and the "asks first" folders. The script therefore also adds these to `sandbox.filesystem.denyRead`:

- `.env`, `.env.local`, `.env.production` and `*adminsdk*.json` anywhere in your home folder
- the folders that ask first, such as `~/.claude/secrets`. Commands in the sandbox cannot read them at all, and nothing asks.

**Projects outside your home folder are not covered until you name them:**

```bash
python3 scripts/setup_permissions.py --sandbox --hide-in /srv/myproject
```

The option can be repeated. If you turned the sandbox on with an earlier version, run the script again to add the missing paths.

It is off by default because it can break other tools. Try it on one project first. What we saw on Linux:

| Inside the sandbox | Result |
|---|---|
| Writing outside the project | Blocked |
| Internet access | Blocked until you add the site to `sandbox.network.allowedDomains` |
| A local database through its Unix socket | Blocked until `sandbox.network.allowAllUnixSockets` is `true`, which opens every other local socket too |
| A local database through `localhost` | Blocked |
| Speed | Searching for the files to hide can slow commands, mostly the first ones, in very large folders |

Claude Code may ask to run a blocked command outside the sandbox. Approve that only for a command you trust, because nothing is hidden from it there.

On Linux it needs `bubblewrap` and `socat`. If it cannot start, the script says why and changes nothing. To turn it off, set `sandbox.enabled` to `false` in `~/.claude/settings.json`.

### Audit a project

```bash
python3 ~/.claude/skills/agent-safety/scripts/audit_permissions.py /path/to/project
```

Every "always allow" you click is saved, and some of those rules are wide enough to undo the protections above, such as `Bash(python3 -c ' *)`. The audit lists them for a project and for your user settings, as `HIGH`, `MEDIUM` or `LOW`. It is read-only, and it masks passwords written in a rule. Remove what you do not need from the file it names.

## What the script changes

It edits one file, `~/.claude/settings.json`:

- Existing settings, hooks and rules are kept; missing rules are added.
- The old file is saved next to it as `settings.json.bak-<date>-<time>`.
- Running it again adds nothing twice.
- If the file is not valid JSON, the script stops without changing it.

It makes no network requests, and neither does the secret check.

## Update

```bash
cd ~/.claude/skills/agent-safety
git pull
python3 scripts/setup_permissions.py
```

An update adds new protections. It does not remove rules that an earlier version added.

## Remove

In `~/.claude/settings.json`, delete the rules you no longer want from `permissions` and the `check_secrets.py` entry from `hooks`, or restore the backup. Then delete `~/.claude/skills/agent-safety`.

## Limits

This reduces accidents. It is not a security boundary.

- The rules cover Claude's own file reads and shell commands it can recognise, such as `cat`. Without the sandbox, a script that opens a file itself can get past them. With it, `.env` files outside your home folder stay readable unless you name their folder with `--hide-in`. A script that runs `git push` itself gets past the push rule and the secret check.
- The secret check knows common formats only. It can miss a secret, and it can raise a false alarm.
- The working rules are instructions to the model, so nothing enforces them.
- The permission rules apply to Claude Code only, not to chats on claude.ai.

For stronger isolation, turn on the sandbox, or run agents as a separate user or in a container without your credentials.

This is a personal project and is not affiliated with Anthropic.

## Tests

```bash
python3 -m unittest discover tests
```

## License

[MIT](LICENSE)
