#!/usr/bin/env python3
"""List risky "allow" rules in the Claude Code settings of a project and of the current user.

Read-only: it never changes a file. Passwords written inside a rule are masked.
Exit code: 0 nothing risky found, 1 something found, 2 the audit could not run.
"""
import argparse, json, os, re, sys

CODE = r"(?:\S*/)?(?:python[\d.]*|node|deno|bun|ruby|perl|php|bash|sh|zsh|pwsh|powershell)"
DATABASE = r"(?:\S*/)?(?:psql|mysql|mariadb|sqlite3|mongosh?|redis-cli|sqlcmd)"
PREFIX = re.compile(r"^(?:(?:[A-Za-z_]\w*=\S*|env|nohup|time|timeout(?:\s+-\S+)*\s+\S+)\s+)+")
SECRET = re.compile(r"(?i)(\b\w*(?:password|passwd|token|secret|api_?key)\w*=)[^\s\"')]+|(://[^\s:/@]+:)[^\s@]+(?=@)")
SYSTEM = re.compile(r"^//(?:usr|bin|lib|proc|sys)\b")

HIGH, MEDIUM, LOW = "HIGH", "MEDIUM", "LOW"


def wild(text):
    return re.search(r"(?<!\\)\*", text) is not None


def judge_bash(command):
    if command.strip() in ("", "*", ":*"):
        return HIGH, "allows every shell command"
    run = PREFIX.sub("", command.strip())
    if re.match(r"(?:sudo|doas|su|eval|xargs|ssh)\b", run) and wild(run):
        return HIGH, "can run any command"
    if re.match(r"(?:docker|podman|kubectl)\s+(?:run|exec)\b", run) and wild(run):
        return HIGH, "can run any command in a container"
    code = re.match(CODE + r"(?=[\s:]|$)(.*)", run, re.S)
    if code:
        rest = code.group(1).strip()
        if rest in ("", "-", "*", ":*") or re.match(r"-\w*[cemr]\w*\s.*", rest, re.S) and wild(rest) or rest.startswith("- "):
            return HIGH, "runs any code"
    if re.search(r"\bodoo(?:-bin)?\s+shell\b|\bmanage\.py\s+shell|\brails\s+(?:c|console)\b|\bartisan\s+tinker\b", run):
        return HIGH, "application shell: runs any code on its database"
    if re.match(DATABASE + r"\b", run) and wild(run):
        return HIGH, "runs any database query, including deletes"
    if re.search(r"(?:^|\s)(?:/var)?/tmp/\S+", run) and (code or re.match(DATABASE + r"\b", run)):
        return MEDIUM, "runs a file from a temporary folder"
    if re.match(r"(?:npx|uvx|pipx\s+run)\b", run) and wild(run):
        return MEDIUM, "downloads and runs packages"
    if re.match(r"(?:\S*/)?(?:pip[\d.]*|npm|pnpm|yarn|gem|cargo|apt|apt-get|brew)\s+(?:install|add|i)\b", run) and wild(run):
        return MEDIUM, "installs any package"
    if code and wild(run):
        return MEDIUM, "runs a program with any arguments"
    if re.match(r"(?:rm|dropdb|dd|mkfs\S*|chmod|chown|kill|pkill|killall)\b", run) and wild(run):
        return MEDIUM, "destructive command with a wildcard"
    if re.match(r"git\b.*\bpush\b", run) and wild(run):
        return MEDIUM, "pushes without asking, unless an ask rule also matches"
    if re.match(r"(?:curl|wget)\b", run) and wild(run):
        return MEDIUM, "sends or downloads anything"
    return None


def judge(rule):
    match = re.match(r"^(\w+)(?:\((.*)\))?$", rule, re.S)
    if not match:
        return None
    tool, content = match.group(1), match.group(2)
    if tool in ("Bash", "PowerShell"):
        result = judge_bash(content or "")
    elif tool in ("Read", "Edit", "Write"):
        verb = "reads" if tool == "Read" else "changes"
        outside = content and re.match(r"//|~", content) and content.endswith("*") and not SYSTEM.match(content)
        if content in (None, "*", "**", "//**"):
            result = MEDIUM, "%s files anywhere, without asking" % verb
        else:
            result = (MEDIUM, "%s a whole folder outside the project rules" % verb) if outside else None
    else:
        result = None
    if not result and SECRET.search(rule):
        result = LOW, "a password or token is written in the rule"
    return result


def mask(text):
    text = SECRET.sub(lambda m: (m.group(1) or m.group(2)) + "***", text).replace("\n", "\\n")
    return text if len(text) <= 110 else text[:107] + "..."


def audit(path):
    with open(path, encoding="utf-8") as f:
        data = json.load(f)
    permissions, found = data.get("permissions") or {}, []
    for number, rule in enumerate(permissions.get("allow") or [], 1):
        result = judge(rule)
        if result:
            found.append(result + ("allow %d: %s" % (number, mask(rule)),))
    if permissions.get("defaultMode") == "bypassPermissions":
        found.append((HIGH, "runs everything without approval", "defaultMode: bypassPermissions"))
    if data.get("enableAllProjectMcpServers") is True:
        found.append((MEDIUM, "trusts every MCP server the project adds", "enableAllProjectMcpServers: true"))
    return sorted(found, key=lambda item: (HIGH, MEDIUM, LOW).index(item[0]))


def main():
    parser = argparse.ArgumentParser(description="List risky allow rules. Changes nothing.")
    parser.add_argument("folder", nargs="?", default=".", help="project folder (default: the current one)")
    folder = os.path.abspath(os.path.expanduser(parser.parse_args().folder))
    if not os.path.isdir(folder):
        print("Not a folder: %s" % folder, file=sys.stderr)
        return 2
    paths = [os.path.join(folder, ".claude", n) for n in ("settings.json", "settings.local.json")]
    paths.append(os.path.expanduser("~/.claude/settings.json"))
    paths = [p for p in dict.fromkeys(paths) if os.path.lexists(p)]
    total, failed = 0, False
    for path in paths:
        print("\n%s" % path)
        try:
            found = audit(path)
        except (OSError, ValueError, AttributeError, TypeError) as error:
            print("  could not be checked: %s" % type(error).__name__)
            failed = True
            continue
        total += len(found)
        for level, reason, what in found:
            print("  %-6s  %s\n          %s" % (level, what, reason))
        if not found:
            print("  nothing risky found")
    print("\n%d risky rules in %d files. Nothing was changed." % (total, len(paths)))
    return 2 if failed else int(total > 0)


if __name__ == "__main__":
    sys.exit(main())
