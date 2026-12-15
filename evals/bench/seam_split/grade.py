"""Grade the seam_split task with seam's grader: the same features, conventions and checks."""
import runpy
import sys
from pathlib import Path

if __name__ == "__main__":
    sys.argv[0] = str(Path(__file__).resolve().parent.parent / "seam" / "grade.py")
    runpy.run_path(sys.argv[0], run_name="__main__")
