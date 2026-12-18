import json
import os
import stat
import tempfile
import unittest
from datetime import datetime
from pathlib import Path
from unittest.mock import patch
from zoneinfo import ZoneInfo

from openpyxl import Workbook

import sanctions


class SanctionsTests(unittest.TestCase):
    def test_config_loads_all_options_and_resolves_relative_paths(self):
        with tempfile.TemporaryDirectory() as directory:
            config_path = Path(directory) / "settings.json"
            config_path.write_text(
                json.dumps(
                    {
                        "registration_mechanism": "cs-can-xlsx",
                        "input": "exports/registrants.xlsx",
                        "output_dir": "sanctions",
                        "alternate_dirs": ["downloads", "/tmp/shared"],
                        "log": None,
                        "yes": False,
                        "conference_id_env": "CACE_CONFERENCE_ID",
                    }
                ),
                encoding="utf-8",
            )

            config = sanctions.load_config(config_path)
            self.assertEqual(config["input"], str((Path(directory) / "exports/registrants.xlsx").resolve()))
            self.assertEqual(config["output_dir"], str((Path(directory) / "sanctions").resolve()))
            self.assertEqual(
                config["alternate_dirs"],
                [str((Path(directory) / "downloads").resolve()), "/tmp/shared"],
            )
            self.assertFalse(config["yes"])

    def test_config_rejects_embedded_conference_id(self):
        with tempfile.TemporaryDirectory() as directory:
            config_path = Path(directory) / "settings.json"
            config_path.write_text('{"conference_id": "not-allowed"}', encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "Do not put the conference ID"):
                sanctions.load_config(config_path)

    def test_empty_log_has_no_cutoff(self):
        with tempfile.TemporaryDirectory() as directory:
            log_path = Path(directory) / "empty.log"
            log_path.touch()
            self.assertIsNone(sanctions.parse_log_cutoff(log_path))
            sanctions.ensure_log(log_path)
            self.assertEqual(
                log_path.read_text(encoding="utf-8"),
                sanctions.LOG_HEADER + "\n",
            )
            self.assertIsNone(sanctions.parse_log_cutoff(log_path))

    def test_cli_options_override_config_values(self):
        with tempfile.TemporaryDirectory() as directory:
            config_path = Path(directory) / "settings.json"
            config_path.write_text(
                json.dumps(
                    {
                        "registration_mechanism": "cs-can-xlsx",
                        "output_dir": "sanctions",
                        "alternate_dirs": ["downloads"],
                        "yes": False,
                    }
                ),
                encoding="utf-8",
            )
            args = sanctions.parse_args(
                [
                    "--config",
                    str(config_path),
                    "--yes",
                    "--alternate-dir",
                    "/tmp/extra",
                ]
            )
            config = sanctions.build_config(args)
            self.assertTrue(config["yes"])
            self.assertEqual(config["alternate_dirs"], ["/tmp/extra"])

    def test_interactive_config_creation_is_reusable_and_private(self):
        with tempfile.TemporaryDirectory() as directory:
            config_path = Path(directory) / "settings.json"
            answers = iter(
                [
                    "",
                    "/my/sanctions",
                    "/my/downloads",
                    "",
                    "",
                    "",
                    "",
                ]
            )
            with patch("builtins.input", side_effect=lambda _: next(answers)):
                sanctions.create_config(config_path)

            config = json.loads(config_path.read_text(encoding="utf-8"))
            self.assertEqual(config["registration_mechanism"], "cs-can-xlsx")
            self.assertEqual(config["alternate_dirs"], ["/my/downloads"])
            self.assertEqual(config["conference_id_env"], "CACE_CONFERENCE_ID")
            self.assertNotIn("conference_id", config)
            self.assertEqual(stat.S_IMODE(config_path.stat().st_mode), 0o600)

    def test_main_processes_input_from_config(self):
        with tempfile.TemporaryDirectory() as directory:
            output_dir = Path(directory) / "sanctions"
            config_path = Path(directory) / "settings.json"
            config_path.write_text(
                json.dumps(
                    {
                        "registration_mechanism": "cs-can-xlsx",
                        "input": str(
                            Path(__file__).parents[1]
                            / "sample/CACE-2027-registrants-2026-12-18-full-export.xlsx"
                        ),
                        "output_dir": str(output_dir),
                        "alternate_dirs": [],
                        "log": None,
                        "yes": True,
                        "conference_id_env": "CACE_CONFERENCE_ID",
                    }
                ),
                encoding="utf-8",
            )
            with (
                patch.dict(os.environ, {"CACE_CONFERENCE_ID": "sample-event"}),
                patch("sys.argv", ["sanctions.py", "--config", str(config_path)]),
                patch("sanctions.confirm", return_value=True) as confirm_mock,
                patch(
                    "sanctions.eastern_now",
                    return_value=datetime(
                        2026,
                        12,
                        18,
                        15,
                        0,
                        tzinfo=ZoneInfo("America/Toronto"),
                    ),
                ),
            ):
                self.assertEqual(sanctions.main(), 0)

            confirm_mock.assert_any_call("Did the upload complete successfully?", False)
            upload_files = list(output_dir.glob("*.txt"))
            self.assertEqual(len(upload_files), 1)
            self.assertEqual(len(upload_files[0].read_text(encoding="utf-8").splitlines()), 3)
            log_lines = (output_dir / "cace-2027-registrant-sanctions-check.log").read_text(
                encoding="utf-8"
            ).splitlines()
            self.assertEqual(log_lines[-1].split("|")[-1], "UPLOADED")

    def test_registration_mechanism_is_required(self):
        with self.assertRaisesRegex(ValueError, "registration mechanism is required"):
            sanctions.build_config(sanctions.parse_args([]))

    def test_registration_mechanism_is_registered_and_selectable(self):
        args = sanctions.parse_args(
            ["--registration-mechanism", "cs-can-xlsx"]
        )
        self.assertEqual(args.registration_mechanism, "cs-can-xlsx")

    def test_unknown_registration_mechanism_is_rejected(self):
        with self.assertRaisesRegex(ValueError, "Unknown registration mechanism"):
            sanctions.extract_registrants(Path("unused.xlsx"), "unknown")

    def test_conference_id_is_read_from_environment(self):
        with patch.dict(os.environ, {"CACE_CONFERENCE_ID": "sample-event"}):
            self.assertEqual(
                sanctions.get_conference_id("CACE_CONFERENCE_ID"),
                "sample-event",
            )

    def test_conference_id_requires_environment_value_and_rejects_semicolons(self):
        with patch.dict(os.environ, {}, clear=True):
            with self.assertRaisesRegex(ValueError, "CACE_CONFERENCE_ID"):
                sanctions.get_conference_id("CACE_CONFERENCE_ID")

        with patch.dict(os.environ, {"CACE_CONFERENCE_ID": "sample;event"}):
            with self.assertRaisesRegex(ValueError, "semicolon"):
                sanctions.get_conference_id("CACE_CONFERENCE_ID")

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

            found = sanctions.find_export_files(
                primary,
                [alternate],
                "cs-can-xlsx",
            )
            self.assertEqual(set(found), {primary_file, alternate_file})

            found = sanctions.find_export_files(primary, [], "cs-can-xlsx")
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
            workbook.close()

            registrants = sanctions.extract_registrants(path, "cs-can-xlsx")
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
            workbook.close()

            with self.assertRaisesRegex(ValueError, "Semicolon"):
                sanctions.extract_registrants(path, "cs-can-xlsx")

    def test_missing_required_attendee_value_is_rejected(self):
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
            sheet.append(["Steven", "Wolfman", None, "2026-12-14 21:16:39"])
            workbook.save(path)
            workbook.close()

            with self.assertRaisesRegex(ValueError, "Attendee Email"):
                sanctions.extract_registrants(path, "cs-can-xlsx")

    def test_log_cutoff_and_pending_roll_back(self):
        with tempfile.TemporaryDirectory() as directory:
            log_path = Path(directory) / "check.log"
            cutoff = datetime(2026, 12, 14, 21, 16, 39, tzinfo=ZoneInfo("America/Toronto"))
            sanctions.ensure_log(log_path)
            source = Path(directory) / "CACE-2027-registrants-test-full-export.xlsx"
            upload = Path(directory) / "upload.txt"
            sanctions.append_log(
                log_path, cutoff, source, "cs-can-xlsx", 3, 2, upload, "PENDING"
            )
            self.assertIsNone(sanctions.parse_log_cutoff(log_path))
            sanctions.mark_pending_uploaded(log_path)
            self.assertEqual(sanctions.parse_log_cutoff(log_path), cutoff)
            sanctions.append_log(
                log_path, cutoff, source, "cs-can-xlsx", 3, 2, upload, "PENDING"
            )
            self.assertTrue(sanctions.remove_pending_log_line(log_path))
            self.assertEqual(sanctions.parse_log_cutoff(log_path), cutoff)


if __name__ == "__main__":
    unittest.main()
