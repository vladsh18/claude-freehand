#!/usr/bin/env python3
"""The person's deny rules, `Bash(...)` entries of permissions.deny, applied by share/shell.py to each command and to
the commands it runs indirectly: a shell started with a command string (`bash -c '…'`, also through `env`, `sudo`,
`xargs` and the like), `eval`, command substitution (`$(…)`, backticks), a heredoc fed to a shell, and the string
literals in an interpreter's inline code (`python3 -c`, `node -e`, `perl -e`, `ruby -e`, `php -r`, `osascript -e`, or
a heredoc fed to one of them), each literal read as a command and a list of literals as one command's words.

Rules come from the --settings file the launcher wrote next to this file (your own and the ones you passed) and from
.claude/settings.json and .claude/settings.local.json in the session's folder and the folders above it up to its
repository's root. A rule is matched as Claude Code matches it: `Bash(git push:*)` a prefix at a word boundary,
`Bash(npm run *)` a pattern where * is anything, `Bash(ls)` the whole command, `Bash` every command.

Not covered, since it cannot be seen in the command's text: a script in a file the command runs, code built at run
time (a variable's value, decoded or concatenated text), a program that runs commands of its own, and aliases or
functions defined in a shell's startup files.

  deny.py <folder> <command>     prints the reason a command is refused, if it is
"""
import fnmatch
import json
import os
import re
import shlex
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
SHELLS = {"bash", "sh", "zsh", "dash", "ksh", "fish"}
# interpreter: the options whose next argument is inline code
INLINE = {"python": ("-c",), "node": ("-e", "--eval", "-p", "--print"), "deno": ("eval",), "bun": ("-e", "--eval"),
          "perl": ("-e", "-E"), "ruby": ("-e",), "php": ("-r",), "osascript": ("-e",), "lua": ("-e",),
          "Rscript": ("-e",), "tclsh": (), "awk": ()}
# words that run the rest of the line as a command, with how many arguments of their own come after their options
WRAPPERS = {"sudo": 0, "env": 0, "nohup": 0, "time": 0, "command": 0, "exec": 0, "nice": 0, "xargs": 0, "timeout": 1,
            "doas": 0, "caffeinate": 0, "stdbuf": 0, "watch": 0, "chronic": 0, "unbuffer": 0}
# their options whose value is the next word, unless it is written with them (-n1, --max-args=1)
VALUED = {"sudo": ("ughpCrtTDRUc",
                   "user group host prompt close-from role type command-timeout chdir chroot other-user"),
          "doas": ("uC", ""), "env": ("uCPSa", "unset chdir split-string argv0"), "nice": ("n", "adjustment"),
          "xargs": ("adEIJLnPRSs", "arg-file delimiter max-args max-procs max-chars process-slot-var"),
          "timeout": ("sk", "signal kill-after"), "exec": ("a", ""), "time": ("fo", "format output"),
          "caffeinate": ("tw", ""), "stdbuf": ("ioe", "input output error"), "watch": ("nq", "interval equexit")}
KEYWORDS = {"if", "then", "elif", "else", "while", "until", "do", "!", "{"}        # a command follows
DEPTH = 6


def interpreter(word: str) -> str | None:
    name = os.path.basename(word)
    base = re.sub(r"[\d.]+$", "", name)                    # python3.14 -> python
    return base if base in INLINE else None


def rules(folder: str) -> list:
    """The Bash deny rules in force for commands run in folder."""
    files = [HERE / "settings.json"]
    here = Path(folder).resolve()
    for d in [here, *here.parents]:
        files += [d / ".claude" / "settings.json", d / ".claude" / "settings.local.json"]
        if (d / ".git").exists() or d == Path.home():
            break
    found = []
    for f in files:
        try:
            deny = json.loads(f.read_text(encoding="utf-8")).get("permissions", {}).get("deny") or []
        except (OSError, ValueError, AttributeError):
            continue
        if not isinstance(deny, list):
            continue
        found += [r for r in deny if isinstance(r, str) and re.fullmatch(r"Bash(\(.*\))?", r.strip(), re.S)
                  and r not in found]
    return found


def matches(rule: str, command: str) -> bool:
    inner = re.fullmatch(r"Bash(?:\((.*)\))?", rule.strip(), re.S).group(1)
    command = " ".join(command.split())
    if inner is None or inner.strip() in ("", "*", ":*"):
        return bool(command)
    inner = inner.strip()
    if inner.endswith(":*"):
        head = " ".join(inner[:-2].split())
        return command == head or command.startswith(head + " ")
    if "*" in inner:
        return fnmatch.fnmatchcase(command, " ".join(inner.split()).replace("[", "[[]"))
    return command == " ".join(inner.split())


def literals(code: str) -> list:
    """The string literals in some code, each read as a command, and each bracketed list of them as one."""
    strings = r"""'((?:[^'\\\n]|\\.)*)'|"((?:[^"\\\n]|\\.)*)"|`([^`]*)`"""
    out = [a or b or c for a, b, c in re.findall(strings, code)]
    for group in re.findall(r"[\[(]\s*((?:(?:" + strings + r")\s*,\s*)+(?:" + strings + r")?)\s*[\])]", code):
        words = [a or b or c for a, b, c in re.findall(strings, group[0])]
        out.append(" ".join(words))
    return [s for s in out if s.strip()]


PLAIN = re.compile(r"[^\\'\"#$()<;&|\n}\]`]+")              # nothing in it matters to scan()
DELIMITER = re.compile(r"(-?)[ \t]*((?:'[^'\n]*'|\"[^\"\n]*\"|\\\n|\\.|[^\s'\"\\;&|()<>])+)")
ANSI = re.compile(r"\$'((?:[^'\\]|\\.)*)'", re.S)            # $'...', where \' does not end it
ESCAPES = {"n": "\n", "t": "\t", "r": "\r", "a": "\a", "b": "\b", "f": "\f", "v": "\v", "e": "\x1b", "E": "\x1b"}
LINE = re.compile(r"((?:[^\\\n]|\\.)*)(?:\n|\Z)", re.S)       # a line with those it goes on to
BLOCK_ENDS = {"done", "}", "fi", "esac"}                   # a heredoc after one goes to a command inside the block


def unescape(text: str) -> str:
    """What is in $'...', as the shell reads it."""
    def one(m):
        s = m[1]
        if s[:2] == "x{":
            return chr(int(s[2:-1], 16) & 255)
        if s[0] in "xuU" and len(s) > 1:
            return chr(min(int(s[1:], 16), 0x10FFFF))
        return chr(int(s, 8) & 255) if s[0] in "01234567" else ESCAPES.get(s, s if s in "\\'\"?" else m[0])
    codes = r"\\(x\{[0-9a-fA-F]+\}|x[0-9a-fA-F]{1,2}|u[0-9a-fA-F]{1,4}|U[0-9a-fA-F]{1,8}|[0-7]{1,3}|.)"
    text = re.sub(codes, one, text, flags=re.S)
    return text.split("\0")[0]                             # the shell's words end at a zero byte


def delimiter(word: str) -> str:
    """What ends a heredoc begun with <<word."""
    word = ANSI.sub(lambda m: shlex.quote(unescape(m[1])), word).replace('$"', '"')
    return re.sub(r"\\(.)|['\"]", r"\1", word)


def body_end(text: str, i: int, end: str, tabs: bool, literal: bool) -> tuple | None:
    """Where the heredoc body that starts at i ends, and where its last line, which is end, does. Unless its delimiter
    was quoted (literal), a line that ends in a backslash goes on in the next, the last one too."""
    if literal:
        m = re.compile(("^\t*" if tabs else "^") + re.escape(end) + "$", re.M).search(text, i)
        return m and (m.start(), m.end())
    for m in LINE.finditer(text, i):
        line = re.sub(r"\\(.)", lambda c: "" if c[1] == "\n" else c[0], m[1], flags=re.S)
        if (line.lstrip("\t") if tabs else line) == end:
            return m.start(), m.end(1)
    return None


def scan(text: str, body: bool = False) -> tuple:
    """A command line as the shell reads it: without its continued lines, comments and heredoc bodies; its heredocs
    and here-strings, as (the commands that may read it, its body, whether the shell expands it); and what is in each
    $(...). Quotes are followed, since a << in quotes, arithmetic, ${...} or a comment starts no heredoc: taking one for
    a heredoc would hide the lines after it. When in doubt the lines stay in the text, where they are checked as
    commands. With body, text is a heredoc's, where only $, ` and \\ mean something."""
    out, size, i, last = [], 0, 0, ""                      # last: the last character put that is not a space
    frames = ["<<" if body else "top"]                     # what is open: ( or $( , (( , " , ${ , "${ , $[
    tick = None                                            # where the open backtick is, if one is
    opened, inside = [], []                                # where each open $( began (else None), and what they held
    breaks, waiting, found = [0], [], []                   # where commands end; heredocs to be read, and read

    def put(piece):
        nonlocal size, last
        out.append(piece)
        size += len(piece)
        last = piece.rstrip()[-1:] or last

    def backtick():
        nonlocal tick
        if tick is not None:                               # in them \\` opens and closes the next ones
            inside.append(re.sub(r"\\([`\\$])", r"\1", "".join(out)[tick:]))
        put("`")
        tick = size if tick is None else None

    def close():
        began = opened.pop()
        frames.pop()
        if began is not None:
            inside.append("".join(out)[began:])

    while i < len(text):
        c, quoted = text[i], frames[-1] in ('"', "<<")
        if c == "\\":
            if text[i + 1:i + 2] != "\n":
                put(text[i:i + 2])
            i += 2
        elif c == "`":
            backtick()
            i += 1
        elif text.startswith("$$", i):                     # the shell's number: the second $ begins nothing
            put("$$")
            i += 2
        elif c == '"' and frames[-1] != "<<":
            if quoted:
                close()
            else:
                frames.append('"')
                opened.append(None)
            put(c)
            i += 1
        elif text.startswith("${", i) or (text.startswith("$[", i) and not quoted):
            frames.append('"${' if c + text[i + 1] == "${" and frames[-1] in ('"', '"${', "<<") else text[i:i + 2])
            opened.append(None)
            put(text[i:i + 2])
            i += 2
        elif (c == "}" and frames[-1].endswith("${")) or (c == "]" and frames[-1] == "$["):
            close()
            put(c)
            i += 1
        elif text.startswith("$(", i) or (c == "(" and not quoted):
            put("$(" if c == "$" else "(")
            i += 2 if c == "$" else 1
            arithmetic = text.startswith("(", i) or (c == "(" and frames[-1] == "((")
            frames.append("((" if arithmetic else "(")
            opened.append(size if c == "$" else None)      # $(( too: `$((a) )` is a substitution
        elif quoted:
            put(c)
            i += 1
        elif c == "$" and frames[-1] != '"${' and (m := ANSI.match(text, i)):
            put(shlex.quote(unescape(m[1])))
            i = m.end()
        elif text.startswith('$"', i):                     # the " is next, and means what it does without the $
            i += 1
        elif c == "'" and frames[-1] != '"${':              # in "${x:-it's}" it is a letter like any other
            end = text.find("'", i + 1)
            if end < 0:
                frames.append("'")
            end = len(text) if end < 0 else end + 1
            put(text[i:end])
            i = end
        elif c == "#" and frames[-1] in ("top", "(") and (not out or out[-1][-1] in " \t\n;&|("):
            m = re.compile("[\n`]" if tick is not None else "\n").search(text, i)       # in backticks it ends with them
            i = m.start() if m else len(text)
        elif c == ")":
            if len(frames) > 1:
                close()
            put(c)
            i += 1
        elif text.startswith("<<<", i):
            if m := DELIMITER.match(text, i + 3):
                found.append((size, re.sub(r"\\(.)|['\"]", r"\1", m[1] + m[2]), False))
            put("<<<")
            i += 3
        elif (text.startswith("<<", i) and frames[-1] in ("top", "(") and (m := DELIMITER.match(text, i + 2))
              and not re.search(r"[]}]", m[2])):               # a[1<<3]=1
            word = m[2].replace("\\\n", "")
            waiting.append((size, bool(m[1]), delimiter(word), bool(re.search(r"[\\'\"]", word))))
            put(text[i:m.end()])
            i = m.end()
        elif c == "\n" and waiting:
            put(c)
            i += 1
            for at, tabs, end, literal in waiting:
                ends = body_end(text, i, end, tabs, literal)
                if not ends:                               # no end: what follows stays in the text
                    found.append((at, text[i:], not literal))
                    break
                found.append((at, text[i:ends[0]], not literal))
                i = ends[1] + 1
            waiting = []
            if len(frames) == 1 and last != "|":           # a pipe goes on after the body
                breaks.append(size)
        else:
            m = PLAIN.match(text, i)
            piece = m[0] if m else c
            put(piece)
            i += len(piece)
            redirected = c == "&" and (text[i - 2:i - 1] in ("<", ">", "|") or text[i:i + 1] == ">")   # 2>&1, &>, |&
            piped = c == "|" and text[i:i + 1] != "|" and text[i - 2:i - 1] != "|"
            if c in ";&|\n" and len(frames) == 1 and not redirected and not piped:
                breaks.append(size)
    line = "".join(out)
    # Something left open, or a # that may not be a comment (it is one after (ls), not after $(ls) or an escaped space):
    # perhaps misread, so every line of it is checked too, whatever quotes or heredoc it is in.
    if len(frames) > 1 or re.search(r"(\)|\\[ \t;&|(])(\\\n)*#", text):
        line += "\n" + re.sub(r"\\\n|[\\'\"]", "", text)
    heredocs = []
    for at, held, expands in found:
        start = max(b for b in breaks if b <= at)
        end = min((b for b in breaks if b > at), default=len(line))
        words = line[start:at].split()
        heredocs.append((line[0 if words and words[0] in BLOCK_ENDS else start:end], held, expands))
    return line, heredocs, inside


REDIRECTED = re.compile(r"<<" + DELIMITER.pattern + r"|\d*>+[|&]?[ \t]*(?:'[^'\n]*'|\"[^\"\n]*\"|[^\s'\";&|()<>])+")


def readers(command: str) -> tuple:
    """(the shell, the interpreter) that may read a heredoc given to this command: any it names, as `sudo -u me bash`,
    `cat <<EOF | sh` and `bash -c "$(cat <<EOF` do, but for the files it writes to. A heredoc no command is seen to
    read counts as a shell's."""
    words = re.findall(r"[\w./+-]+", REDIRECTED.sub(" ", command))
    if not words:
        return "a shell", None
    names = [os.path.basename(w) for w in words]
    shell = next((n for n in names if n in SHELLS or n == "eval"), None)
    if not shell and words[0] in (".", "source"):
        shell = words[0]
    return shell, next((n for n in names if interpreter(n)), None)


def simple_commands(text: str) -> list:
    """The words of each simple command in a command line, split at ; & | && || ( ) and new lines."""
    try:
        lex = shlex.shlex(text, posix=True, punctuation_chars=";&|()<>\n")
        lex.whitespace = " \t\r"
        lex.whitespace_split = True
        lex.commenters = ""                                # scan() took them out; shlex would drop the new line too
        tokens = list(lex)
    except ValueError:                                     # unbalanced quotes: what words there are
        tokens = re.findall(r"[;&|()<>\n]+|[^\s;&|()<>]+", re.sub(r"[\\'\"]", "", text))
    out, words, target = [], [], False
    for t in tokens:
        if t and set(t) <= set(";&|()<>\n"):               # one token for signs side by side, as in `;>f rm x`
            if set(t) & set(";|()\n") or t == "&" or t.startswith(("&&", "&<")):
                out.append(words)
                words = []
            elif len(words) == 1 and words[0].isdigit():   # the 2 of a 2>f that comes before the command
                words = []
            target = t[-1] in "<>" or t in (">&", "<&")    # a redirection: its target is not a word of the command
        elif target:
            target = False
        else:
            words.append(t)
    out.append(words)
    return [ws for ws in out if ws]


def check(text: str, deny: list, depth: int = 0, via: str = "", seen: dict | None = None) -> tuple | None:
    """(rule, the command it matched, how it was run) for the first denied command in text, else None. seen: the texts
    checked so far and how deep, each looked at once: a scan names what is in each $(...), those inside it too, so
    without it n of them in one another would be checked n to the power of DEPTH times."""
    seen = {} if seen is None else seen
    if depth > DEPTH or not text.strip() or seen.get(text, DEPTH + 1) <= depth:
        return None
    seen[text] = depth
    line, heredocs, inside = scan(text)
    for *_, held, expands in heredocs:                     # $(...) in a heredoc runs, whatever reads the heredoc;
                                                           # one found in it joins the list, and is read in its turn
        if expands:
            _, more, held_inside = scan(held, body=True)
            heredocs += more
            inside += held_inside
    for command, body, _ in heredocs:
        shell, language = readers(command)
        hit = check(body, deny, depth + 1, f"a heredoc fed to {shell}", seen) if shell else None
        if not hit and language:
            hit = code(body, deny, depth, f"a heredoc fed to {language}", seen)
        if hit:
            return hit
    for found in [*inside, *(a or b for a, b in re.findall(r"\$\(([^()]*)\)|`([^`]*)`", text))]:
        hit = check(found, deny, depth + 1, "command substitution", seen)
        if hit:
            return hit
    # read again without what can come right before a command: `true`rm x, ${x#; }rm x, a[1<<3]=1 rm x
    bare = re.sub(r"`[^`]*`|\$\{[^}\n]*\}", "", re.sub(r"\b[A-Za-z_]\w*\[[^]\n]*\]\+?=", "a=", line))
    for words in (ws for each in dict.fromkeys((line, bare)) for ws in simple_commands(each)):
        hit = words_check(words, deny, depth, via, seen)
        if hit:
            return hit
    return None


def code(text: str, deny: list, depth: int, via: str, seen: dict) -> tuple | None:
    for lit in literals(text):
        hit = check(lit, deny, depth + 1, via, seen)
        if hit:
            return hit
    return None


def wrapped(first: str, rest: list) -> tuple:
    """(the words of the command a wrapper runs, or the text that it has a shell or itself read as one)."""
    short, long = VALUED.get(first, ("", ""))
    while rest and (rest[0].startswith("-") or re.fullmatch(r"[A-Za-z_]\w*=.*", rest[0], re.S)):
        word, rest = rest[0], rest[1:]
        if word == "--":
            break
        name, given, value = word.partition("=") if word.startswith("--") else (word, "", "")
        if word.startswith("--"):
            takes = name[2:] in long.split()
        elif word.startswith("-"):                         # -0n 1: the first that takes a value has the rest of them
            at = next((i for i, c in enumerate(word) if i and c in short), 0)
            takes, name, given = at > 0, "-" + word[at], word[at + 1:]
            value = given
        else:
            continue
        if takes and not given:
            value, rest = "".join(rest[:1]), rest[1:]
        if first == "env" and name in ("-S", "--split-string"):
            return [], " ".join([value, *rest])
    rest = rest[WRAPPERS[first]:]
    return ([], " ".join(rest)) if first == "watch" else (rest, "")


def words_check(words: list, deny: list, depth: int, via: str, seen: dict) -> tuple | None:
    while True:                                            # once for the command, and for each wrapper before it
        while words and (words[0] in KEYWORDS or re.fullmatch(r"[A-Za-z_]\w*\+?=.*", words[0], re.S)):  # FOO=1 cmd
            words = words[1:]
        if not words:
            return None
        first = os.path.basename(words[0])
        line = " ".join([first, *words[1:]])
        for rule in deny:
            if matches(rule, line) or matches(rule, " ".join(words)):
                return rule, line, via
        rest = words[1:]
        if first not in WRAPPERS:
            break
        via = via or f"run through {first}"
        words, text = wrapped(first, rest)
        if text:
            return check(text, deny, depth + 1, via, seen)
    if first == "eval":
        return check(" ".join(rest), deny, depth + 1, "eval", seen)
    if first in SHELLS:
        for i, w in enumerate(rest[:-1]):
            if w.startswith("-") and not w.startswith("--") and "c" in w:
                return check(rest[i + 1], deny, depth + 1, f"{first} {w}", seen)
        return None
    kind = interpreter(first)
    if kind:
        for i, w in enumerate(rest[:-1]):
            if w in INLINE[kind] or (kind == "python" and w.startswith("-") and w.endswith("c") and "-" != w):
                return code(rest[i + 1], deny, depth, f"{first} {w}", seen)
    return None


def refused(folder: str, command: str) -> str | None:
    """Why the command is refused, naming the rule, or None."""
    deny = rules(folder)
    hit = check(command, deny) if deny else None
    if not hit:
        return None
    rule, line, via = hit
    return f"the deny rule {rule} matches `{line[:200]}`" + (f", run inside {via}" if via else "")


if __name__ == "__main__":
    print(refused(sys.argv[1], sys.argv[2]) or "")
