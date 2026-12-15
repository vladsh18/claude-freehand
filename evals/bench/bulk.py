"""The bulk of a larger bench repository: modules about other things, each with its rules in code, a test, and a
section of the design doc. A real project's conventions sit among many such parts, stated once; this gives a task that
size without the parts mattering to it. Deterministic for a seed.

write(work, package, topics, seed) writes <package>/<module>.py (package may be dotted) and tests/test_<module>.py per
topic and returns the doc sections as Markdown, joined. sections() is the same, one string per topic. A topic is
(module, thing, [(field, kind, value), ...]) with kind one of "max", "min", "one_of", "required"; topics(n, seed) makes
n of them for a repository too large to read whole."""
import random
from pathlib import Path

OPENINGS = [
    "This part of the system grew out of a spreadsheet that one person kept up to date by hand.",
    "Most of the questions people ask about this area come down to the rules below.",
    "The rules here were agreed with the people who do the work every day, and change rarely.",
    "This area is small, but other parts lean on it, so its rules are kept strict.",
    "What follows is the result of several rounds of review; the reasons are in the history notes.",
    "The rules below are the ones the code enforces; anything not listed is left to people's judgement.",
]
WHY = [
    "The limit came from a real incident, written up in the history notes, and nobody has asked to lift it since.",
    "People asked for this to be configurable once; it was not worth it, and the constant stayed.",
    "When the rule was looser, the reports at the end of the month needed fixing by hand.",
    "The number is a compromise between what the front desk wanted and what the office could check.",
    "The values were chosen to match the forms on paper, which are still used when the system is down.",
]
USES = [
    "The front desk reads these every morning before the doors open, and the office again at the end of the week.",
    "Most changes in this area are made by the operations lead, a few times a year, after a meeting about them.",
    "The checks run whenever a record is saved; a record that fails one is shown back to the person who typed it.",
    "Reports in this area are printed on Mondays and pinned up in the staff room, so their layout matters more than "
    "their speed.",
    "Records here are kept for seven years, as the regulator asks, and then removed by the yearly clean-up.",
    "Nobody outside the clinic sees these records, so they carry first names and short notes rather than codes.",
    "There was a plan to move this area into the hospital group's system; it was dropped, and the plan is in the "
    "history notes.",
    "Two people know this area well; when both are away, changes wait.",
]
OPEN = [
    "Open question: whether the limit should differ at weekends. Nobody has needed it yet.",
    "Open question: whether old records should be archived sooner. The answer depends on the regulator.",
    "Open question: whether the paper form can be retired. Not while the system has no offline mode.",
    "Open question: whether to warn instead of refusing. The front desk prefers refusing.",
]
CLOSINGS = [
    "Questions about this area go to the operations lead; changes to its rules need a note in the history section.",
    "A change here is reviewed by someone who works in the area, not only by an engineer.",
    "Nothing in this area talks to the network; it is plain functions over dicts.",
    "Tests for this module live next to the others in tests/ and run in well under a second.",
]


def rule_text(thing, field, kind, value):
    if kind == "max":
        return f"A {thing}'s `{field}` is at most {value}."
    if kind == "min":
        return f"A {thing}'s `{field}` is at least {value}."
    if kind == "one_of":
        return f"A {thing}'s `{field}` is one of " + ", ".join(f"`{v}`" for v in value) + "."
    return f"Every {thing} has a `{field}`; an empty one is refused."


def code(module, thing, rules):
    var = thing.replace(" ", "_")
    lines = [f'"""{thing.capitalize()}s: the checks the design doc lists for them."""', "", ""]
    lines += [f"def problems({var}):", f'    """What is wrong with a {thing}, as a list of messages; empty when it is '
              f'fine."""', "    out = []"]
    for field, kind, value in rules:
        get = f"{var}.get({field!r})"
        if kind == "max":
            lines += [f"    if {get} is not None and {get} > {value}:", f"        out.append('{field} over {value}')"]
        elif kind == "min":
            lines += [f"    if {get} is not None and {get} < {value}:", f"        out.append('{field} under {value}')"]
        elif kind == "one_of":
            lines += [f"    if {get} not in {tuple(value)!r}:", f"        out.append('{field} not allowed')"]
        else:
            lines += [f"    if not {get}:", f"        out.append('{field} missing')"]
    lines += ["    return out", ""]
    return "\n".join(lines)


def test(package, module, thing, rules):
    thing = thing.replace(" ", "_")
    good = {}
    for field, kind, value in rules:
        good[field] = value if kind in ("max", "min") else value[0] if kind == "one_of" else "x"
    field, kind, value = rules[0]
    bad = dict(good, **{field: (value + 1 if kind == "max" else value - 1 if kind == "min" else
                                "??" if kind == "one_of" else "")})
    return (f"import unittest\n\nfrom {package}.{module} import problems\n\n\n"
            f"class {module.title().replace('_', '')}(unittest.TestCase):\n"
            f"    def test_a_good_{thing}(self):\n        self.assertEqual(problems({good!r}), [])\n\n"
            f"    def test_a_bad_{thing}(self):\n        self.assertEqual(len(problems({bad!r})), 1)\n\n\n"
            "if __name__ == \"__main__\":\n    unittest.main()\n")


WHOSE = ["guest", "member", "venue", "season", "youth", "senior", "trail", "boat", "court", "pitch", "studio", "choir",
         "garden", "coach", "match", "league", "camp", "shop", "junior", "family", "chapter", "board", "kitchen",
         "gym", "pool", "hall", "festival", "workshop", "office", "river", "harbour", "archive", "media"]
WHAT = [("bookings", "booking"), ("passes", "pass"), ("fixtures", "fixture"), ("rotas", "rota"), ("keys", "key"),
        ("lockers", "locker"), ("kits", "kit"), ("awards", "award"), ("loans", "loan"), ("permits", "permit"),
        ("trips", "trip"), ("courses", "course"), ("surveys", "survey"), ("grants", "grant"), ("notices", "notice"),
        ("badges", "badge"), ("inspections", "inspection"), ("repairs", "repair"), ("deliveries", "delivery"),
        ("rentals", "rental"), ("waivers", "waiver"), ("sponsors", "sponsor"), ("tickets", "ticket"),
        ("lessons", "lesson"), ("trials", "trial"), ("reviews", "review"), ("logs", "log"), ("rosters", "roster"),
        ("tours", "tour"), ("menus", "menu"), ("tallies", "tally"), ("slots", "slot")]
FIELDS = ["hours", "days", "places", "seats", "items", "copies", "weeks", "pages", "people", "minutes", "visits",
          "boxes", "rounds", "levels", "points"]
CHOICES = [("kind", ["standard", "special", "trial"]), ("status", ["open", "held", "closed"]),
           ("size", ["small", "medium", "large"]), ("day", ["mon", "wed", "sat", "sun"]),
           ("channel", ["letter", "email", "phone"])]
NEEDED = ["owner", "contact", "reference", "title", "location", "approver"]


def topics(n, seed):
    """n topics with made-up names and rules, every one different."""
    rng = random.Random(seed)
    pairs = [(w, m) for w in WHOSE for m in WHAT]
    rng.shuffle(pairs)
    out = []
    for whose, (many, one) in pairs[:n]:
        rules = [(f, "max", rng.randint(3, 400)) for f in rng.sample(FIELDS, rng.randint(1, 2))]
        field, values = rng.choice(CHOICES)
        rules += [(field, "one_of", values), (rng.choice(NEEDED), "required", None)]
        out.append((f"{whose}_{many}", f"{whose} {one}", rules))
    return out


def write(work, package, topics, seed):
    return "\n".join(sections(work, package, topics, seed))


def sections(work, package, topics, seed):
    rng = random.Random(seed)
    work = Path(work)
    folder = work / package.replace(".", "/")
    folder.mkdir(parents=True, exist_ok=True)
    (work / "tests").mkdir(parents=True, exist_ok=True)
    sections = []
    for module, thing, rules in topics:
        (folder / f"{module}.py").write_text(code(module, thing, rules))
        (work / "tests" / f"test_{module}.py").write_text(test(package, module, thing, rules))
        body = [rng.choice(OPENINGS) + " " + " ".join(rng.sample(USES, 2)),
                f"`{package.replace('.', '/')}/{module}.py` holds the checks for {thing}s."]
        body += [rule_text(thing, *r) + " " + w for r, w in zip(rules, rng.sample(WHY, len(rules)))]
        body += [rng.choice(OPEN), rng.choice(CLOSINGS)]
        sections.append(f"### {module.replace('_', ' ').capitalize()}\n\n" + "\n\n".join(body) + "\n")
    return sections
