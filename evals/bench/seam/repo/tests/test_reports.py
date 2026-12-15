import os
import tempfile
import unittest
from datetime import date, datetime, timezone

from clinic import store
from clinic.reports import count_between, visits_on


class Reports(unittest.TestCase):
    def setUp(self):
        self.path = os.path.join(tempfile.mkdtemp(), "visits.jsonl")
        for patient, at in (("p-2", "2024-05-02T15:00:00Z"), ("p-1", "2024-05-02T17:30:00Z"),
                            ("p-2", "2024-05-02T19:00:00Z"), ("p-3", "2024-05-03T16:00:00Z")):
            store.append(self.path, {"patient": patient, "desk": "north", "at": at})

    def test_visits_on_a_day(self):
        self.assertEqual(visits_on(self.path, date(2024, 5, 2)), ["p-1", "p-2"])

    def test_count_between(self):
        self.assertEqual(count_between(self.path, datetime(2024, 5, 2, 14, 0, tzinfo=timezone.utc),
                                       datetime(2024, 5, 2, 20, 0, tzinfo=timezone.utc)), 3)


if __name__ == "__main__":
    unittest.main()
