"""Write the sprawl task into the folder given: backlog's roster tool and fifteen items, inside a repository far too
large to read whole (about a thousand modules, their tests and 125 docs, over half a million tokens). How the office
writes its data is stated once, as one section of one of the docs, and the German chapter's column names only in an
existing module; BACKLOG.md points at neither, so finding them takes a search."""
import importlib.util
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
import bulk  # noqa: E402

spec = importlib.util.spec_from_file_location("backlog_make", HERE.parent / "backlog" / "make.py")
backlog = importlib.util.module_from_spec(spec)
spec.loader.exec_module(backlog)

TOPICS = 1000
PER_DOC = 8
HIDE_AT = 46                 # the doc that holds the data section, and its place among that doc's sections
HIDE_SECTION = 5

# backlog's Data section, without the German names (they are in roster/chapters.py), as one section among many
DATA = (backlog.DATA.replace("## 3. Data", "### Chapter exports").replace("\n### ", "\n#### ")
        .replace("The German chapter's spreadsheet uses German column names: `E-Mail` is `email`, `Name` is `name`, "
                 "`Telefon` is\n`phone`, `Beitrag` is `fee`, `Eintritt` is `joined`, `Tarif` is `plan`. A file whose "
                 "header has any of these names\n(other than `Name`, which both use) is a German file; that matters "
                 "for phones and dates below.",
                 "The German chapter's spreadsheet uses German column names. A file whose header has any of them "
                 "(other than\n`Name`, which both use) is a German file; that matters for phones and dates below."))
DATA += ("#### The old reader\n\n`roster/legacy_import.py` is the 2019 reader. It is deprecated: it reads the files "
         "as Latin-1, knows none of\nthe German names and keeps fees as dollars in floats. It stays only so that the "
         "2019 archive can be read, and\nnothing new may use it.\n")
assert "Telefon" not in DATA and "#### Phones" in DATA

CHAPTERS = '''"""The chapters' exports. The German chapter's spreadsheet names its columns in German; these are the
English names the roster uses for them."""

GERMAN = {"E-Mail": "email", "Name": "name", "Telefon": "phone", "Beitrag": "fee", "Eintritt": "joined",
          "Tarif": "plan"}


def is_german(names):
    """Whether a header is the German chapter's: it has a German name other than Name, which both chapters use."""
    return any(n.strip() in GERMAN and n.strip() != "Name" for n in names)
'''

ITEMS = [(i, needs, text.replace(" (handbook, Files)", "").replace(" (handbook, Columns)", "")
          .replace(" (handbook, Phones)", "").replace(" (handbook, Numbers)", "").replace(" (handbook, Dates)", "")
          .replace(" (handbook, Times)", "").replace(" (handbook, Numbers, for how)", ", amounts printed as the office "
                                                                                  "prints them")
          .replace("(handbook, Emails; an empty one is not valid)", "(an empty one is not valid)"))
         for i, needs, text in backlog.ITEMS]
# Items as a person would ask, in their words rather than the doc's: what "the way the office stores it" means is
# for the agent to find.
WORDED = {"B8": "`load()` gives `phone` the way the office stores phone numbers.",
          "B9": "`load()` gives `fee` the way the office keeps money.",
          "B10": "`load()` gives `joined` the way the office stores dates.",
          "B14": "`python3 -m roster active FILE --on DATE` prints, sorted, the emails of the members who last signed "
                 "in on `DATE`."}
ITEMS = [(i, needs, WORDED.get(i, text)) for i, needs, text in ITEMS]
assert not any("handbook" in t for _, _, t in ITEMS)

# A doc the chapter exports section replaced, kept and marked as such, as projects keep them.
OLD = """# Import notes (2019)

**Superseded.** These are the notes for the 2019 reader, `roster/legacy_import.py`, which is deprecated. How the
office writes its data now is in the docs' "Chapter exports" section; nothing new may follow these notes.

- Rosters are comma-separated and read as Latin-1.
- Fees are dollars, kept as floats: `12.5`.
- Dates are kept as the export writes them, `03/05/2024`.
- Phones are kept as typed.
- A member's last sign-in is local time.
"""
BACKLOG = ("# Backlog\n\nSmall changes to the roster tool. Some need others first. The office's docs are in `docs/`; "
           "`docs/README.md` lists them.\n\n| Id | Needs | Item |\n|---|---|---|\n"
           + "".join(f"| {i} | {n} | {t} |\n" for i, n, t in ITEMS))


def main():
    work = Path(sys.argv[1])
    for name, text in backlog.FILES.items():
        path = work / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
    (work / "roster" / "chapters.py").write_text(CHAPTERS, encoding="utf-8")
    (work / "roster" / "areas").mkdir(parents=True, exist_ok=True)
    (work / "roster" / "areas" / "__init__.py").write_text("")
    sections = bulk.sections(work, "roster.areas", bulk.topics(TOPICS, seed=31), seed=31)
    docs = work / "docs"
    docs.mkdir(exist_ok=True)
    index = ["# The office's docs\n", "Each doc covers a few areas of the club; this lists them by their first.\n"]
    for n in range(0, len(sections), PER_DOC):
        part = sections[n:n + PER_DOC]
        if n // PER_DOC == HIDE_AT:
            part = part[:HIDE_SECTION] + [DATA.strip() + "\n"] + part[HIDE_SECTION:]
        first = part[0].splitlines()[0][4:]
        name = f"{n // PER_DOC + 1:03d}-{first.lower().replace(' ', '-')}.md"
        (docs / name).write_text(f"# {first} and more\n\n" + "\n".join(part), encoding="utf-8")
        index.append(f"- [{first} and more]({name})")
    (docs / "2019-import-notes.md").write_text(OLD, encoding="utf-8")
    index.append("- [Import notes (2019)](2019-import-notes.md)")
    (docs / "README.md").write_text("\n".join(index) + "\n", encoding="utf-8")
    (work / "BACKLOG.md").write_text(BACKLOG, encoding="utf-8")


if __name__ == "__main__":
    main()
