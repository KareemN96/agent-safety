#!/usr/bin/env python3
"""Add the agent-safety rules to the current user's Claude Code settings.

Merges into ~/.claude/settings.json: existing settings and hooks are kept, a backup
is made first, and running it again changes nothing. Run as the user to set up, no sudo.
"""
import argparse, json, os, platform, shutil, subprocess, sys, tempfile, time

parser = argparse.ArgumentParser(description="Add the agent-safety rules to Claude Code user settings.")
parser.add_argument("--check", action="store_true", help="show what is missing, change nothing")
parser.add_argument("--ask-read", action="append", default=[], metavar="PATH",
                    help="extra path pattern that must be approved before reading")
parser.add_argument("--sandbox", action="store_true",
                    help="also turn on the Claude Code sandbox (try it on one project first)")
parser.add_argument("--hide-in", action="append", default=[], metavar="FOLDER",
                    help="with the sandbox: folder outside your home folder whose .env files scripts must not read")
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
        "Bash(rm -r *)", "Bash(rm -rf *)", "Bash(rm -fr *)",
        "Bash(git reset --hard)", "Bash(git reset --hard *)", "Bash(git clean *)",
        "Bash(dropdb *)",
        "Bash(gh repo delete *)", "Bash(gh repo edit *)", "Bash(gh pr merge *)",
    ],
}

RULES["ask"] += ["Read(%s)" % p for p in args.ask_read]


def sandbox_hidden_paths(perms):
    """Paths for sandbox.filesystem.denyRead.

    The sandbox applies deny rules for a fixed path to scripts by itself. It does not apply
    "any folder" deny rules (//**/name) or ask rules, so those are listed again here.
    A pattern starting at / has no effect there, so it must start at a named folder.
    """
    folders = ["~"] + [os.path.abspath(os.path.expanduser(f)) for f in args.hide_in]
    found = []
    for rule in perms["deny"]:
        if rule.startswith("Read(//**/"):
            found += ["%s/**/%s" % (folder, rule[len("Read(//**/"):-1]) for folder in folders]
    for rule in perms["ask"]:
        if rule.startswith(("Read(~/", "Read(//")) and not rule.startswith("Read(//**"):
            target = rule[len("Read("):-1]
            target = target[1:] if target.startswith("//") else target
            found.append(target[:-3] if target.endswith("/**") else target)
    return found


def sandbox_problem():
    """Say why the sandbox cannot start here, or return None."""
    system = platform.system()
    if system == "Windows":
        return "this script does not set it up on Windows"
    if system != "Linux":
        return None
    missing = [tool for tool in ("bwrap", "socat") if not shutil.which(tool)]
    if missing:
        return "missing: %s (on Debian or Ubuntu: sudo apt install bubblewrap socat)" % ", ".join(missing)
    test = subprocess.run(["bwrap", "--ro-bind", "/", "/", "--unshare-user", "--unshare-net", "true"],
                          capture_output=True, text=True)
    if test.returncode:
        return "bwrap cannot start: %s" % test.stderr.strip()
    return None


missing_folders = [f for f in args.hide_in if not os.path.isdir(os.path.expanduser(f))]
if missing_folders:
    sys.exit("Not a folder, nothing changed: %s" % ", ".join(missing_folders))

if args.sandbox:
    problem = sandbox_problem()
    if problem:
        sys.exit("The sandbox cannot be turned on, nothing changed. %s" % problem)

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

if perms.get("disableBypassPermissionsMode") != "disable":
    perms["disableBypassPermissionsMode"] = "disable"
    added += 1
    print("setting: bypass permissions mode turned off")

# If the skill is deleted the hook must do nothing: python exits 2 for a missing file,
# and exit 2 would block every command.
checker = os.path.join(os.path.dirname(os.path.abspath(__file__)), "check_secrets.py").replace("\\", "/")
python = "python" if os.name == "nt" else "python3"
command = '[ ! -f "%s" ] || %s "%s"' % (checker, python, checker)
groups = data.setdefault("hooks", {}).setdefault("PreToolUse", [])
ours = [h for g in groups for h in g.get("hooks", []) if "check_secrets.py" in h.get("command", "")]
if not ours:
    groups.append({"matcher": "Bash", "hooks": [{"type": "command", "command": command, "timeout": 60}]})
    added += 1
    print("hook: check for secrets before git commit and git push")
elif ours[0]["command"] != command:
    ours[0]["command"] = command
    added += 1
    print("hook: path to the secret check updated")

if args.sandbox and data.setdefault("sandbox", {}).get("enabled") is not True:
    data["sandbox"]["enabled"] = True
    added += 1
    print("setting: sandbox turned on")

if data.get("sandbox", {}).get("enabled") is True:
    hidden = data["sandbox"].setdefault("filesystem", {}).setdefault("denyRead", [])
    for p in sandbox_hidden_paths(perms):
        if p not in hidden:
            hidden.append(p)
            added += 1
            print("sandbox, hidden from scripts: %s" % p)
elif args.hide_in:
    sys.exit("--hide-in needs the sandbox: add --sandbox. Nothing changed.")

if not added:
    print("Already up to date:", path)
    sys.exit(0)

if args.check:
    print("%d changes needed in %s (nothing changed)" % (added, path))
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
print("Made %d changes in %s" % (added, path))
