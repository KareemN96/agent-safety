#!/usr/bin/env python3
"""Claude Code PreToolUse hook: stop a git commit or push that contains a secret.

Reads the hook input from stdin. Exit 2 blocks the command and tells Claude why;
the message names the file, line and kind of secret, never the value.
"""
import json, os, re, shlex, subprocess, sys

PATTERNS = [
    ("private key", r"-----BEGIN (?:[A-Z]+ )*PRIVATE KEY"),
    ("AWS access key", r"\b(?:AKIA|ASIA)[0-9A-Z]{16}\b"),
    ("GitHub token", r"\b(?:gh[pousr]_[A-Za-z0-9]{36,}|github_pat_[A-Za-z0-9_]{50,})"),
    ("Anthropic or OpenAI key", r"\bsk-(?:ant|proj|svcacct)-[A-Za-z0-9_-]{20,}"),
    ("Slack token", r"\bxox[abeprs]-[A-Za-z0-9-]{20,}"),
    ("Google API key", r"\bAIza[0-9A-Za-z_-]{35}"),
    ("Figma token", r"\bfigd_[A-Za-z0-9_-]{20,}"),
    ("Stripe live key", r"\b[rs]k_live_[A-Za-z0-9]{20,}"),
    ("password in a URL", r"\b[a-z][a-z0-9+.-]*://[^\s:/@'\"{}$<>]+:[^\s:/@'\"{}$<>]{6,}@"),
]
PATTERNS = [(kind, re.compile(p)) for kind, p in PATTERNS]
ASSIGNED = re.compile(r"(?i)(?:password|passwd|secret|token|api_?key)['\"]?\s*[:=]\s*['\"]([^'\"\s]{20,})['\"]")
PLACEHOLDER = re.compile(r"(?i)example|placeholder|change_?me|your[_-]|dummy|x{4,}|[<{$]")
SECRET_FILE = re.compile(r"(?:^|/)(?:\.env(?:\.(?:local|production))?|id_(?:rsa|ed25519|ecdsa)|[^/]*adminsdk[^/]*\.json)$")

WORD = r"(?:\"[^\"\n]*\"|'[^'\n]*'|[^\s;&|()]+)"
STEP = re.compile(
    r"(?:^|[\s;&|(])(?:cd\s+(?P<cd>%s)"
    r"|git(?P<opts>(?:\s+(?:-[Cc]\s+%s|--?[\w-]+(?:=%s)?))*)\s+(?P<sub>add|commit|push)\b(?P<rest>[^;&|\n]*))"
    % (WORD, WORD, WORD))


def git(folder, *args):
    run = subprocess.run(["git", "-C", folder] + list(args), capture_output=True, timeout=25)
    return run.returncode, run.stdout.decode("utf-8", "replace")


def words(text):
    try:
        return shlex.split(text)
    except ValueError:
        return text.split()


def scan_line(line):
    for kind, pattern in PATTERNS:
        if pattern.search(line):
            return kind
    for value in ASSIGNED.findall(line):
        if re.search(r"\d", value) and re.search(r"[A-Za-z]", value) and not PLACEHOLDER.search(value):
            return "password, token or key in quotes"
    return None


def scan_diff(diff, found):
    name, number = "?", 0
    for line in diff.splitlines():
        if line.startswith("+++ "):
            name = line[4:].strip().strip('"')
            name = name[2:] if name.startswith("b/") else name
            if SECRET_FILE.search(name):
                found.add((name, 0, "secret file"))
        elif line.startswith("@@"):
            start = re.search(r"\+(\d+)", line)
            number = int(start.group(1)) if start else 0
        elif line.startswith("+"):
            kind = scan_line(line[1:])
            if kind:
                found.add((name, number, kind))
            number += 1


DIFF = ("--no-color", "--no-ext-diff", "--no-textconv", "-U0", "--src-prefix=a/", "--dst-prefix=b/")


def scan_worktree(folder, names, found):
    """Scan files that the same command is about to stage."""
    top = git(folder, "rev-parse", "--show-toplevel")[1].strip()
    for name in names:
        if git(top, "ls-files", "--error-unmatch", "--", name)[0] == 0:
            scan_diff(git(top, "diff", *DIFF, "HEAD", "--", name)[1], found)
            continue
        if SECRET_FILE.search(name):
            found.add((name, 0, "secret file"))
        full = os.path.join(top, name)
        if os.path.isfile(full) and not os.path.islink(full) and os.path.getsize(full) < 5000000:
            with open(full, encoding="utf-8", errors="replace") as f:
                for number, line in enumerate(f, 1):
                    kind = scan_line(line)
                    if kind:
                        found.add((name, number, kind))


def check(command, cwd):
    found, folder = set(), cwd
    for step in STEP.finditer(command):
        if step.group("cd"):
            target = os.path.expanduser(os.path.expandvars((words(step.group("cd")) or ["."])[0]))
            target = os.path.join(folder, target)
            folder = target if os.path.isdir(target) else folder
            continue
        here, options = folder, words(step.group("opts") or "")
        for flag, value in zip(options, options[1:]):
            if flag == "-C":
                target = os.path.join(here, os.path.expanduser(os.path.expandvars(value)))
                here = target if os.path.isdir(target) else here
        if git(here, "rev-parse", "--git-dir")[0]:
            continue
        rest = words(step.group("rest"))
        if step.group("sub") == "add":
            listed = git(here, "add", "--dry-run", *[os.path.expanduser(w) for w in rest])[1]
            scan_worktree(here, re.findall(r"^add '(.*)'$", listed, re.M), found)
        elif step.group("sub") == "commit":
            scan_diff(git(here, "diff", "--cached", *DIFF)[1], found)
            if any(w == "--all" or re.match(r"-[a-z]*a", w) for w in rest):
                scan_diff(git(here, "diff", *DIFF)[1], found)
        else:
            scan_diff(git(here, "log", "-p", "--format=", *DIFF, "HEAD", "--not", "--remotes")[1], found)
    return sorted(found)


def main():
    data = json.load(sys.stdin)
    command = (data.get("tool_input") or {}).get("command") or ""
    if "git" not in command:
        return 0
    found = check(command, data.get("cwd") or os.getcwd())
    if not found:
        return 0
    print("Blocked: this commit or push seems to contain a secret.", file=sys.stderr)
    for name, number, kind in found[:20]:
        print("- %s%s: %s" % (name, ":%d" % number if number else "", kind), file=sys.stderr)
    print("Do not print the value or work around this check. Tell the user. A real secret must be "
          "removed (and replaced if it was ever pushed). If it is a false alarm, the user can run "
          "the git command in their own terminal.", file=sys.stderr)
    return 2


if __name__ == "__main__":
    try:
        sys.exit(main())
    except Exception as error:  # exit 1 is reported but does not block
        print("agent-safety secret check did not run: %s" % type(error).__name__, file=sys.stderr)
        sys.exit(1)
