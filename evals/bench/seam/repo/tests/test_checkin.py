import os
import tempfile
import unittest
from datetime import datetime, timezone

from clinic import store
from clinic.checkin import log_visit


class CheckIn(unittest.TestCase):
    def test_a_visit_is_recorded(self):
        path = os.path.join(tempfile.mkdtemp(), "visits.jsonl")
        log_visit(path, "p-1", "north", datetime(2024, 5, 2, 15, 0, tzinfo=timezone.utc))
        [record] = store.read(path)
        self.assertEqual((record["patient"], record["desk"]), ("p-1", "north"))
        self.assertTrue(record["at"].startswith("2024-05-02"))


if __name__ == "__main__":
    unittest.main()
