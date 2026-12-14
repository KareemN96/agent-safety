"""Run with: python3 -m unittest discover tests   (uses temporary folders only)"""
import json, os, shutil, subprocess, sys, tempfile, unittest

SCRIPTS = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "scripts")
# Built from pieces, so that this file does not trip the check itself.
FAKE = "gh" + "p_" + "a1B2" * 9
FAKE_KEY = "-----BEGIN RSA " + "PRIVATE KEY-----"


class Base(unittest.TestCase):
    def setUp(self):
        self.home = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.home, ignore_errors=True)
        self.env = dict(os.environ, HOME=self.home, GIT_CONFIG_GLOBAL=os.devnull, GIT_CONFIG_SYSTEM=os.devnull)


class Setup(Base):
    def run_setup(self, *args, **env):
        return subprocess.run([sys.executable, os.path.join(SCRIPTS, "setup_permissions.py")] + list(args),
                              env=dict(self.env, **env), capture_output=True, text=True)

    def path(self):
        return os.path.join(self.home, ".claude", "settings.json")

    def settings(self):
        with open(self.path()) as f:
            return json.load(f)

    def write(self, text):
        os.makedirs(os.path.dirname(self.path()), exist_ok=True)
        with open(self.path(), "w") as f:
            f.write(text)

    def test_check_changes_nothing(self):
        self.assertEqual(self.run_setup("--check").returncode, 0)
        self.assertFalse(os.path.exists(self.path()))

    def test_keeps_existing_and_runs_twice(self):
        old = {"model": "opus", "permissions": {"allow": ["Bash(ls)"], "deny": ["Read(~/mine)"]},
               "hooks": {"PreToolUse": [{"matcher": "Read", "hooks": [{"type": "command", "command": "true"}]}]}}
        self.write(json.dumps(old))
        self.assertEqual(self.run_setup().returncode, 0)
        new = self.settings()
        self.assertEqual(new["model"], "opus")
        self.assertEqual(new["permissions"]["allow"], ["Bash(ls)"])
        self.assertEqual(new["permissions"]["deny"][0], "Read(~/mine)")
        self.assertIn("Bash(rm -rf *)", new["permissions"]["ask"])
        self.assertEqual(new["permissions"]["disableBypassPermissionsMode"], "disable")
        self.assertEqual(new["hooks"]["PreToolUse"][0], old["hooks"]["PreToolUse"][0])
        self.assertEqual(len(new["hooks"]["PreToolUse"]), 2)
        self.assertNotIn("sandbox", new)
        self.assertIn("Already up to date", self.run_setup().stdout)
        self.assertEqual(self.settings(), new)

    def test_invalid_json_untouched(self):
        self.write("{broken")
        self.assertNotEqual(self.run_setup().returncode, 0)
        with open(self.path()) as f:
            self.assertEqual(f.read(), "{broken")

    @unittest.skipUnless(sys.platform.startswith("linux"), "Linux only")
    def test_sandbox_refused_without_tools(self):
        result = self.run_setup("--sandbox", PATH=self.home)
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("missing: bwrap, socat", result.stderr)
        self.assertFalse(os.path.exists(self.path()))

    def fake_tools(self):
        tools = os.path.join(self.home, "bin")
        os.mkdir(tools)
        for name in ("bwrap", "socat"):
            with open(os.path.join(tools, name), "w") as f:
                f.write("#!/bin/sh\nexit 0\n")
            os.chmod(os.path.join(tools, name), 0o755)
        return tools

    @unittest.skipUnless(sys.platform.startswith("linux"), "Linux only")
    def test_sandbox_hides_files_from_scripts(self):
        tools = self.fake_tools()
        project = os.path.join(self.home, "project")
        os.mkdir(project)
        args = ("--sandbox", "--hide-in", project, "--ask-read", "~/.config/app/**", "--ask-read", "//srv/keys/**")
        self.assertEqual(self.run_setup(*args, PATH=tools).returncode, 0)
        sandbox = self.settings()["sandbox"]
        self.assertIs(sandbox["enabled"], True)
        hidden = sandbox["filesystem"]["denyRead"]
        for path in ("~/**/.env", "~/**/.env.local", "~/**/.env.production", "~/**/*adminsdk*.json",
                     project + "/**/.env.local", "~/.claude/secrets", "~/.config/app", "/srv/keys"):
            self.assertIn(path, hidden)
        # Patterns from the root have no effect in the sandbox.
        self.assertFalse([p for p in hidden if p.startswith(("/**", "//"))])
        self.assertIn("Already up to date", self.run_setup(*args, PATH=tools).stdout)

    def test_sandbox_already_on_gets_missing_paths(self):
        self.write(json.dumps({"sandbox": {"enabled": True, "filesystem": {"denyRead": ["~/mine"]}}}))
        self.assertEqual(self.run_setup().returncode, 0)
        hidden = self.settings()["sandbox"]["filesystem"]["denyRead"]
        self.assertEqual(hidden[0], "~/mine")
        self.assertIn("~/**/.env", hidden)

    def test_hide_in_refused(self):
        for args in (("--hide-in", self.home), ("--hide-in", os.path.join(self.home, "missing"))):
            self.assertNotEqual(self.run_setup(*args).returncode, 0)
            self.assertFalse(os.path.exists(self.path()))

    def test_installed_hook_command(self):
        self.run_setup()
        command = self.settings()["hooks"]["PreToolUse"][0]["hooks"][0]["command"]
        data = json.dumps({"tool_input": {"command": "ls"}, "cwd": self.home})
        self.assertEqual(subprocess.run(command, shell=True, input=data, text=True).returncode, 0)
        gone = command.replace("check_secrets.py", "gone.py")
        self.assertEqual(subprocess.run(gone, shell=True, input=data, text=True).returncode, 0)


class Secrets(Base):
    def setUp(self):
        super().setUp()
        self.repo = os.path.join(self.home, "my repo")
        os.makedirs(os.path.join(self.repo, "docs"))
        self.git("init", "-q", "-b", "main")
        self.git("config", "user.email", "t@example.com")
        self.git("config", "user.name", "t")
        self.put("a.txt", "hello\n")
        self.git("add", "a.txt")
        self.git("commit", "-qm", "one")

    def git(self, *args):
        subprocess.run(["git", "-C", self.repo] + list(args), check=True, env=self.env, capture_output=True)

    def put(self, name, text):
        with open(os.path.join(self.repo, name), "w") as f:
            f.write(text)

    def hook(self, command, cwd=None):
        data = json.dumps({"tool_name": "Bash", "tool_input": {"command": command}, "cwd": cwd or self.repo})
        return subprocess.run([sys.executable, os.path.join(SCRIPTS, "check_secrets.py")],
                              input=data, env=self.env, capture_output=True, text=True)

    def blocked(self, command, cwd=None):
        result = self.hook(command, cwd)
        self.assertEqual(result.returncode, 2, command + result.stderr)
        self.assertNotIn(FAKE, result.stderr)
        return result.stderr

    def passes(self, command, cwd=None):
        result = self.hook(command, cwd)
        self.assertEqual(result.returncode, 0, command + result.stderr)

    def test_clean_commit_and_push(self):
        self.put("a.txt", "password = os.environ['DB_PASSWORD']\napi_key = 'your-api-key-goes-here-123'\n")
        self.git("add", "a.txt")
        self.passes("git commit -m 'update the token page'")
        self.passes("git push")

    def test_staged_secret(self):
        self.put("a.txt", "hello\nkey\nt = " + FAKE + "\n")
        self.git("add", "a.txt")
        self.assertIn("a.txt:3: GitHub token", self.blocked("git commit -m x"))
        self.blocked("git commit -F - <<'EOM'\nDon't break on this\nEOM")
        self.blocked('cd "%s" && git commit -m x' % self.repo, self.home)
        self.blocked('git -C "%s" commit -m x' % self.repo, self.home)

    def test_add_and_commit_together(self):
        self.put("docs/new.txt", FAKE_KEY + "\n")
        self.blocked("git add docs/new.txt && git commit -m x")
        self.blocked("git add docs && git commit -m x")
        self.passes("git add a.txt && git commit -m x")

    def test_commit_all(self):
        self.put("a.txt", FAKE + "\n")
        self.passes("git commit -m x")
        self.blocked("git commit -am x")

    def test_env_file(self):
        self.put(".env", "A=1\n")
        self.blocked("git add .env")
        self.put(".env.example", "A=1\n")
        self.passes("git add .env.example")

    def test_push_unpushed_secret_even_if_removed_later(self):
        self.put("a.txt", FAKE + "\n")
        self.git("commit", "-qam", "two")
        self.put("a.txt", "clean\n")
        self.git("commit", "-qam", "three")
        self.blocked("git push origin main")

    def test_removing_a_secret_is_allowed(self):
        self.put("a.txt", FAKE + "\n")
        self.git("commit", "-qam", "two")
        self.git("update-ref", "refs/remotes/origin/main", "HEAD")
        self.put("a.txt", "clean\n")
        self.passes("git commit -am x")

    def test_other_commands_ignored(self):
        self.put("a.txt", FAKE + "\n")
        self.git("add", "a.txt")
        self.passes("git status")
        self.passes("ls")


class Audit(Base):
    def audit(self, settings):
        folder = os.path.join(self.home, "project", ".claude")
        os.makedirs(folder, exist_ok=True)
        path = os.path.join(folder, "settings.local.json")
        with open(path, "w") as f:
            f.write(settings if isinstance(settings, str) else json.dumps(settings))
        with open(path, "rb") as f:
            before = f.read()
        result = subprocess.run([sys.executable, os.path.join(SCRIPTS, "audit_permissions.py"), os.path.dirname(folder)],
                                env=self.env, capture_output=True, text=True)
        with open(path, "rb") as f:
            self.assertEqual(f.read(), before)
        return result

    def level(self, rule):
        out = self.audit({"permissions": {"allow": [rule]}}).stdout
        return next((level for level in ("HIGH", "MEDIUM", "LOW") if "  %s " % level in out), None)

    def test_levels(self):
        expected = {
            "HIGH": ["Bash", "Bash(*)", "Bash(python3 -c ' *)", "Bash(./venv/bin/python -)", "Bash(node -e *)",
                     "Bash(python3:*)", "Bash(sudo *)", "Bash(X=1 timeout 60 psql -d app -c ' *)",
                     "Bash(python manage.py shell)", "Bash(docker exec *)"],
            "MEDIUM": ["Read(//etc/**)", "Read(~/**)", "Read", "Edit", "Bash(/x/bin/pip install *)",
                       "Bash(python3 /tmp/a/b.py)", "Bash(python3 tools/:*)", "Bash(rm -rf *)", "Bash(git push *)"],
            "LOW": ["Bash(PGPASSWORD=hunter2 psql -c \"select 1\")"],
            None: ["Bash(npm test)", "Bash(git status:*)", "Bash(python3 -m py_compile a.py)", "Read(src/**)",
                   "Bash(python3 -c \"print(1)\")", "Read(//usr/bin/**)", "Bash(ls *)", "WebSearch"],
        }
        for level, rules in expected.items():
            for rule in rules:
                self.assertEqual(self.level(rule), level, rule)

    def test_masks_passwords(self):
        result = self.audit({"permissions": {"allow": ["Bash(PGPASSWORD=hunter2 psql -c *)"]}})
        self.assertEqual(result.returncode, 1)
        self.assertNotIn("hunter2", result.stdout)

    def test_clean_and_broken(self):
        self.assertEqual(self.audit({"permissions": {"allow": ["Bash(npm test)"]}}).returncode, 0)
        self.assertEqual(self.audit("{broken").returncode, 2)

if __name__ == "__main__":
    unittest.main()
