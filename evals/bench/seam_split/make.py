"""Write the seam_split task into the folder given: seam's clinic service, features and tests, inside a repository far
too large to read whole (about a thousand modules, their tests and 125 docs). Its design is spread over the docs: how
visits are written is one section of one doc, the partners' formats a section of another, the history (the deprecated
module) of a third; DESIGN.md is a short map. Five agents building one feature each must each find what concerns
theirs."""
import importlib.util
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
import bulk  # noqa: E402

spec = importlib.util.spec_from_file_location("seam_make", HERE.parent / "seam" / "make.py")
seam = importlib.util.module_from_spec(spec)
spec.loader.exec_module(seam)

TOPICS = 1000
PER_DOC = 8


def section(text, title):
    """One of seam's chapters as a section among the docs' others: its own heading demoted and named."""
    lines = text.strip().splitlines()
    body = "\n".join(lines[1:]).replace("\n### ", "\n#### ")
    return f"### {title}\n{body}\n"


VISITS = section(seam.VISITS.split("## 4. More areas")[0], "Visits")
PARTNERS = section(seam.PARTNERS, "Partners")
HISTORY_TEXT, MODULES = seam.HISTORY.split("## 7. Modules")
HISTORY = section(HISTORY_TEXT, "History of the service")
HIDE = {17: (3, VISITS), 64: (6, PARTNERS), 102: (1, HISTORY)}       # doc: (its place there, the section)

DESIGN = ("# Lakeside Clinic: design\n\n" + seam.OVERVIEW.split("## 1. Overview")[1].split("## 2. Areas")[0].strip()
          + "\n\nThe rest of the design is spread over the docs in `docs/`, a few areas each; `docs/README.md` lists "
          "them.\n\n## Modules" + MODULES)
TASKS = seam.TASKS.replace("`DESIGN.md` is how the clinic's data works.",
                           "`DESIGN.md` and the docs it points to are how the clinic's data works.")
assert TASKS != seam.TASKS


def main():
    work = Path(sys.argv[1])
    for name, text in seam.CORE.items():
        path = work / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text)
    (work / "clinic" / "areas").mkdir(parents=True, exist_ok=True)
    (work / "clinic" / "areas" / "__init__.py").write_text("")
    sections = bulk.sections(work, "clinic.areas", bulk.topics(TOPICS, seed=41), seed=41)
    docs = work / "docs"
    docs.mkdir()
    index = ["# The clinic's docs\n", "Each doc covers a few areas; this lists them by their first.\n"]
    for n in range(0, len(sections), PER_DOC):
        part = sections[n:n + PER_DOC]
        if n // PER_DOC in HIDE:
            at, text = HIDE[n // PER_DOC]
            part = part[:at] + [text] + part[at:]
        first = part[0].splitlines()[0][4:]
        name = f"{n // PER_DOC + 1:03d}-{first.lower().replace(' ', '-')}.md"
        (docs / name).write_text(f"# {first} and more\n\n" + "\n".join(part))
        index.append(f"- [{first} and more]({name})")
    (docs / "README.md").write_text("\n".join(index) + "\n")
    (work / "DESIGN.md").write_text(DESIGN)
    (work / "TASKS.md").write_text(TASKS)


if __name__ == "__main__":
    main()
