import os
import tempfile
import unittest
from datetime import datetime
from pathlib import Path
from unittest.mock import patch
from zoneinfo import ZoneInfo

from openpyxl import Workbook

import sanctions


class SanctionsTests(unittest.TestCase):
    def test_conference_id_is_read_from_environment(self):
        with patch.dict(os.environ, {"CACE_CONFERENCE_ID": "sample-event"}):
            self.assertEqual(sanctions.get_conference_id(), "sample-event")

    def test_conference_id_requires_environment_value_and_rejects_semicolons(self):
        with patch.dict(os.environ, {}, clear=True):
            with self.assertRaisesRegex(ValueError, "CACE_CONFERENCE_ID"):
                sanctions.get_conference_id()

        with patch.dict(os.environ, {"CACE_CONFERENCE_ID": "sample;event"}):
            with self.assertRaisesRegex(ValueError, "semicolon"):
                sanctions.get_conference_id()

    def test_find_export_checks_primary_and_alternate_directories(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            primary = root / "sanctions"
            alternate = root / "downloads"
            primary.mkdir()
            alternate.mkdir()

            primary_file = primary / "CACE-2027-registrants-primary-full-export.xlsx"
            alternate_file = alternate / "CACE-2027-registrants-alternate-full-export.xlsx"
            primary_file.touch()
            alternate_file.touch()

            found = sanctions.find_export_files(primary, [alternate])
            self.assertEqual(set(found), {primary_file, alternate_file})

            found = sanctions.find_export_files(primary, [])
            self.assertEqual(found, [primary_file])

    def test_format_eastern_daylight_and_standard(self):
        eastern = ZoneInfo("America/Toronto")
        self.assertEqual(
            sanctions.format_eastern(datetime(2026, 7, 14, 21, 16, 39, tzinfo=eastern)),
            "14-JUL-2026 21:16:39 EDT",
        )
        self.assertEqual(
            sanctions.format_eastern(datetime(2026, 12, 14, 21, 16, 39, tzinfo=eastern)),
            "14-DEC-2026 21:16:39 EST",
        )

    def test_extract_filters_and_formats_output(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "CACE-2027-registrants-test-full-export.xlsx"
            workbook = Workbook()
            sheet = workbook.active
            sheet.title = "In person"
            sheet.append(
                [
                    "Attendee First Name",
                    "Attendee Last Name",
                    "Attendee Email",
                    "Order Date",
                ]
            )
            sheet.append(["Steven", "Wolfman", "wolf@mail.ubc.ca", "2026-12-14 21:16:39"])
            workbook.save(path)

            registrants = sanctions.extract_registrants(path)
            self.assertEqual(len(registrants), 1)
            self.assertEqual(registrants[0][:3], ("Wolfman", "Steven", "wolf@mail.ubc.ca"))

    def test_semicolon_is_rejected(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "CACE-2027-registrants-test-full-export.xlsx"
            workbook = Workbook()
            sheet = workbook.active
            sheet.append(
                [
                    "Attendee First Name",
                    "Attendee Last Name",
                    "Attendee Email",
                    "Order Date",
                ]
            )
            sheet.append(["Steven;Bad", "Wolfman", "wolf@mail.ubc.ca", "2026-12-14 21:16:39"])
            workbook.save(path)

            with self.assertRaisesRegex(ValueError, "Semicolon"):
                sanctions.extract_registrants(path)

    def test_log_cutoff_and_pending_roll_back(self):
        with tempfile.TemporaryDirectory() as directory:
            log_path = Path(directory) / "check.log"
            cutoff = datetime(2026, 12, 14, 21, 16, 39, tzinfo=ZoneInfo("America/Toronto"))
            sanctions.ensure_log(log_path)
            source = Path(directory) / "CACE-2027-registrants-test-full-export.xlsx"
            upload = Path(directory) / "upload.txt"
            sanctions.append_log(log_path, cutoff, source, 3, 2, upload, "PENDING")
            self.assertIsNone(sanctions.parse_log_cutoff(log_path))
            sanctions.mark_pending_uploaded(log_path)
            self.assertEqual(sanctions.parse_log_cutoff(log_path), cutoff)
            sanctions.append_log(log_path, cutoff, source, 3, 2, upload, "PENDING")
            self.assertTrue(sanctions.remove_pending_log_line(log_path))
            self.assertEqual(sanctions.parse_log_cutoff(log_path), cutoff)


if __name__ == "__main__":
    unittest.main()
