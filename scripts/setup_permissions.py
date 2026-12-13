#!/usr/bin/env python3
"""Add the safety permission rules to the current Linux user's Claude Code settings.

Merges into ~/.claude/settings.json: existing settings and hooks are kept, a backup
is made first, and running it again changes nothing. Run as the user to set up, no sudo.
"""
import argparse, json, os, shutil, sys, tempfile, time

parser = argparse.ArgumentParser(description="Add safety permission rules to Claude Code user settings.")
parser.add_argument("--check", action="store_true", help="show what is missing, change nothing")
parser.add_argument("--ask-read", action="append", default=[], metavar="PATH",
                    help="extra path pattern that must be approved before reading")
args = parser.parse_args()

if hasattr(os, "geteuid") and os.geteuid() == 0:
    sys.exit("Run this as the normal user, not with sudo.")

RULES = {
    "deny": [
        "Read(~/.ssh/**)", "Read(~/.gnupg/**)", "Read(~/.aws/**)", "Read(~/.netrc)",
        "Read(~/.pgpass)", "Read(~/.git-credentials)", "Read(~/.config/gh/hosts.yml)",
        "Read(~/.claude/.credentials.json)", "Read(~/.local/share/keyrings/**)",
        "Read(//**/.env)", "Read(//**/.env.local)", "Read(//**/.env.production)",
        "Read(//**/*adminsdk*.json)",
    ],
    "ask": [
        "Read(~/.claude/secrets/**)",
        "Bash(git push)", "Bash(git push *)",
        "Bash(git -C * push)", "Bash(git -C * push *)",
        "Bash(git -c * push)", "Bash(git -c * push *)",
    ],
}

RULES["ask"] += ["Read(%s)" % p for p in args.ask_read]

path = os.path.realpath(os.path.expanduser("~/.claude/settings.json"))
exists = os.path.exists(path)
data = {}
if exists:
    try:
        with open(path, encoding="utf-8") as f:
            data = json.load(f)
    except ValueError as e:
        sys.exit("%s is not valid JSON, nothing changed: %s" % (path, e))

perms = data.setdefault("permissions", {})
added = 0
for kind, rules in RULES.items():
    current = perms.setdefault(kind, [])
    new = [r for r in rules if r not in current]
    current += new
    added += len(new)
    for r in new:
        print("%s: %s" % (kind, r))

if not added:
    print("Already up to date:", path)
    sys.exit(0)

if args.check:
    print("%d rules missing from %s (nothing changed)" % (added, path))
    sys.exit(0)

os.makedirs(os.path.dirname(path), exist_ok=True)
if exists:
    backup = "%s.bak-%s" % (path, time.strftime("%Y%m%d-%H%M%S"))
    shutil.copy2(path, backup)
    print("Backup:", backup)
fd, tmp = tempfile.mkstemp(dir=os.path.dirname(path))
with os.fdopen(fd, "w", encoding="utf-8") as f:
    json.dump(data, f, indent=2, ensure_ascii=False)
    f.write("\n")
if exists:
    shutil.copymode(path, tmp)
os.replace(tmp, path)
print("Added %d rules to %s" % (added, path))
