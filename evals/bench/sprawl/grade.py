"""Grade the sprawl task: the same fifteen items, probes and DONE.txt as backlog, whose grader this runs."""
import importlib.util
from pathlib import Path

spec = importlib.util.spec_from_file_location("backlog_grade", Path(__file__).resolve().parent.parent / "backlog" /
                                              "grade.py")
grade = importlib.util.module_from_spec(spec)
spec.loader.exec_module(grade)

if __name__ == "__main__":
    grade.main()
