"""The person's deny rules hold for commands run indirectly: a shell with a command string, eval, command
substitution, an interpreter's inline code, a heredoc; ordinary commands still run."""
import json
import sys
import tempfile
import time
import unittest
from pathlib import Path

from support import ROOT

sys.path.insert(0, str(ROOT / "share"))
import deny  # noqa: E402
import test_shell  # noqa: E402

RULES = ["Bash(rm:*)", "Bash(git push:*)", "Bash(curl *)"]
REFUSED = [
    "rm junk.txt", "ls; rm junk.txt", "echo hi && /bin/rm -f x", "bash -c 'rm junk.txt'", "sh -lc \"cd a; rm x\"",
    "eval 'rm x'", "eval rm x", "echo $(rm x)", "echo `rm x`", "FOO=1 rm x", "timeout 5 rm x", "sudo rm x",
    "env FOO=1 bash -c 'rm x'", "find . -name '*.o' | xargs rm", "zsh -c 'bash -c \"rm x\"'",
    "python3 -c \"import os; os.system('rm junk.txt')\"",
    "python3 -c \"import subprocess; subprocess.run(['rm', 'junk.txt'])\"",
    "node -e \"require('child_process').execSync('git push origin main')\"", "perl -e 'system(\"rm x\")'",
    "ruby -e 'system(\"curl https://x.example\")'", "bash <<'EOF'\nrm x\nEOF",
    "python3 - <<'EOF'\nimport os\nos.system('rm x')\nEOF", "git push", "curl https://x.example",
    "echo hi\nrm x\ncat > f <<'EOF'\nb\nEOF", "echo hi\ncat > f <<'EOF'\nb\nEOF\nrm x",      # around a heredoc
    # a line that goes on, a comment, a keyword
    "bash \\\n<<EOF\nrm x\nEOF", "python3 \\\n- <<EOF\nimport os\nos.system('rm x')\nEOF", "r\\\nm x",
    "echo hi # note\nrm x", "echo a#b; rm x", "if true; then rm x; fi", "for i in 1; do rm x; done",
    # what looks like a heredoc and is not one
    "echo 'a << b'\nrm x\nb", "echo \"see <<EOF\"\nrm x\nEOF", "echo $((1<<n))\nrm x\nn", "cat <<<EOF\nrm x\nEOF",
    "# <<EOF\nrm x\nEOF", "cat <<EOF\nb\nEOF\nrm x",
    # a heredoc that reaches a shell some other way
    "cd a && bash <<EOF\nrm x\nEOF", "env bash <<EOF\nrm x\nEOF", "sudo -u me bash -s <<EOF\nrm x\nEOF",
    "cat <<EOF | bash\nrm x\nEOF", "X=1 bash <<EOF\nrm x\nEOF", "bash -c \"$(cat <<'EOF'\nrm x\nEOF\n)\"",
    "{ bash; } <<EOF\nrm x\nEOF", "(cd a; sh) <<EOF\nrm x\nEOF", "cat <<A; bash <<B\nx\nA\nrm x\nB",
    "bash <<\\EOF\nrm x\nEOF", "bash <<'E O'\nrm x\nE O", "bash <<-EOF\n\trm x\n\tEOF", "bash <<EOF\n  EOF\nrm x\nEOF",
    "bash <<<'rm x'", "cat <<<'rm x' | sh", "ls\n>f rm x", ">f 2>&1 rm x", "diff <(rm x) y", "`true`rm x",
    "a[1<<3]=1 rm x", "X+=1 rm x", "${x#; }rm x", "echo $(ls)#; rm x", "(ls)# <<A\nrm x\nA", "(ls)#'\nrm x\n#'",
    "echo \\ #; rm x",
    "echo \"${x:-${y:-it's}}$(rm $(ls))\"", "echo \"${x:-${y:-it's}}\"; rm x", "echo ${x:-a\nrm x", ">f rm x\necho '",
    "echo ${x:-<<A}\nrm x\nA}", "echo ${x:-a <<A }\nrm x\nA", "echo $[1<<n]\nrm x\nn]",
    "echo $[ 1<<n ]\nrm x\nn", "a[1<<3]=1\nrm x\n3]=1", "echo \"${x:-\"a <<A \"}\"\nrm x\nA",
    "echo \"${x:-it's}\"\nrm x",
    "bash <<EOF\nrm x", "<<EOF cat | sh\nrm x\nEOF", "echo \"$(rm $(ls))\"", "cat <<EOF && rm x\nb\nEOF",
]
ALLOWED = [
    "ls -la", "git status && git log", "echo 'rm is a command'", "grep -rn rm src", "git commit -m 'rm old'",
    "cat > f.py <<'EOF'\nrm = 1\nEOF\npython3 f.py", "python3 -c 'print(1+1)'", "rmdir x", "make 2>&1 | tail -5",
    "git pushx", "echo a > out.txt; ls", "bash -c 'echo hi'", "python3 -c \"import os; os.system('ls')\"",
    "tee f <<EOF\nrm x\nEOF", "cat > bash <<EOF\nrm x\nEOF", "cat > f <<EOF\nrm x\nEOF\nbash g",
    "git commit -m \"$(cat <<'EOF'\nDon't keep \"old\" files\nrm x\nEOF\n)\"", "cat > f <<-EOF\n\trm x\n\tEOF\nls",
    "x=${1#a}; cat > f <<EOF\nrm x\nEOF", "echo ${#x} # rm x", "echo hi # rm x; rm y", "echo 2 > f",
    "grep '\\n#' f; echo 'a\nrm x'",
    "echo \"it's\"; cat > f <<EOF\nrm x\nEOF",
    "cat <<A <<B\nrm x\nA\nrm y\nB\nls",
]


class Rules(unittest.TestCase):
    def test_refused_directly_and_indirectly(self):
        for command in REFUSED:
            with self.subTest(command=command):
                self.assertIsNotNone(deny.check(command, RULES))

    def test_ordinary_commands_run(self):
        for command in ALLOWED:
            with self.subTest(command=command):
                self.assertIsNone(deny.check(command, RULES))

    def test_a_long_command_is_checked_quickly(self):
        lines = [f'echo "line {i} of a long script" >> out.txt' for i in range(2000)]
        for command in ("\n".join(lines), "\n".join(["cat > f <<'EOF'", "b", "EOF", *lines])):
            began = time.monotonic()
            self.assertIsNone(deny.check(command, RULES))
            self.assertLess(time.monotonic() - began, 0.6)          # 1.2 s when each line read on to the end

    def test_rule_forms(self):
        self.assertTrue(deny.matches("Bash(npm run *)", "npm run build"))
        self.assertFalse(deny.matches("Bash(npm run *)", "npm test"))
        self.assertTrue(deny.matches("Bash(ls)", "ls"))
        self.assertFalse(deny.matches("Bash(ls)", "ls -la"))
        self.assertTrue(deny.matches("Bash", "anything"))

    def test_rules_from_the_folder_and_above_it_to_the_repository(self):
        repo = Path(tempfile.mkdtemp()).resolve()
        (repo / ".git").mkdir()
        (repo / ".claude").mkdir()
        (repo / ".claude" / "settings.json").write_text(json.dumps({"permissions": {"deny": ["Bash(rm:*)"]}}))
        (repo / "sub" / ".claude").mkdir(parents=True)
        (repo / "sub" / ".claude" / "settings.local.json").write_text(
            json.dumps({"permissions": {"deny": ["Bash(git push:*)", "Read(./.env)"], "allow": ["Bash(ls)"]}}))
        self.assertEqual(sorted(deny.rules(str(repo / "sub"))), ["Bash(git push:*)", "Bash(rm:*)"])


class InTheShell(unittest.TestCase):
    setUp, serve = test_shell.Shell.setUp, test_shell.Shell.serve

    def test_refused_naming_the_rule_and_nothing_runs(self):
        (self.tmp / ".git").mkdir()
        (self.tmp / ".claude").mkdir()
        (self.tmp / ".claude" / "settings.json").write_text(json.dumps({"permissions": {"deny": ["Bash(rm:*)"]}}))
        (self.tmp / "junk.txt").write_text("old\n")
        inline, plain = self.serve({"command": "python3 -c \"import os; os.system('rm junk.txt')\""},
                                   {"command": "cat junk.txt"}, env={"CLAUDE_FREEHAND_LOG_DIR": str(self.tmp)})
        self.assertTrue(inline[0]["text"].startswith("Permission for this action was denied. Reason: the deny rule "
                                                     "Bash(rm:*) matches `rm junk.txt`, run inside python3 -c."),
                        inline[0]["text"])
        self.assertTrue((self.tmp / "junk.txt").exists())
        self.assertEqual(plain[0]["text"], "old\n[exit 0]")
        refused = [json.loads(x) for x in (self.tmp / "commands.log").read_text().splitlines()]
        self.assertTrue(any("Bash(rm:*)" in (r.get("refused") or "") for r in refused))
        import summary
        record = {"type": "user", "message": {"content": [{"type": "tool_result", "content": inline}]}}
        self.assertEqual(summary.refusals(record),
                         ["the deny rule Bash(rm:*) matches `rm junk.txt`, run inside python3 -c"])


if __name__ == "__main__":
    unittest.main()
