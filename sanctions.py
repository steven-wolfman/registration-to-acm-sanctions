#!/usr/bin/env python3

import argparse
import os
import re
import sys
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

from openpyxl import load_workbook


TORONTO = ZoneInfo("America/Toronto")
EXPORT_PATTERN = re.compile(r"^CACE-2027-registrants-(.+)-full-export\.xlsx$", re.IGNORECASE)
LOG_HEADER = (
    "Eastern cutoff|Source file|Source date or ID|Registrant count|"
    "Included count|Upload file|Status"
)


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Create an ACM conference sanctions upload file."
    )
    parser.add_argument("--input", type=Path, help="Registrant export .xlsx file")
    parser.add_argument(
        "--output-dir",
        type=Path,
        help="Sanctions directory for upload files and the log",
    )
    parser.add_argument(
        "--alternate-dir",
        type=Path,
        action="append",
        default=[],
        metavar="DIRECTORY",
        help=(
            "Alternate directory to check for sanctions exports; repeat to add "
            "multiple directories (for example, a default browser download folder)"
        ),
    )
    parser.add_argument(
        "--log",
        type=Path,
        help="Path to the sanctions log",
    )
    parser.add_argument("--yes", action="store_true", help="Skip confirmation prompts")
    return parser.parse_args()


def get_conference_id() -> str:
    conference_id = os.environ.get("CACE_CONFERENCE_ID", "").strip()
    if not conference_id:
        raise ValueError(
            "Set CACE_CONFERENCE_ID in the environment using your approved "
            "secret-storage method."
        )
    if ";" in conference_id:
        raise ValueError("CACE_CONFERENCE_ID must not contain a semicolon.")
    return conference_id


def eastern_now() -> datetime:
    return datetime.now(TORONTO)


def format_eastern(value: datetime) -> str:
    if value.tzinfo is None:
        value = value.replace(tzinfo=TORONTO)
    else:
        value = value.astimezone(TORONTO)
    month = value.strftime("%b").upper()
    zone = value.strftime("%Z")
    return f"{value.day:02d}-{month}-{value.year:04d} {value.hour:02d}:{value.minute:02d}:{value.second:02d} {zone}"


def parse_registration_date(value) -> datetime:
    if isinstance(value, datetime):
        parsed = value
    elif isinstance(value, str):
        parsed = datetime.fromisoformat(value.strip())
    else:
        raise ValueError(f"Invalid registration date: {value!r}")

    if parsed.tzinfo is None:
        return parsed.replace(tzinfo=TORONTO)
    return parsed.astimezone(TORONTO)


def parse_log_cutoff(log_path: Path) -> datetime | None:
    if not log_path.exists():
        return None

    for line in reversed(log_path.read_text(encoding="utf-8").splitlines()):
        if not line or line == LOG_HEADER:
            continue
        fields = line.split("|")
        if len(fields) < 7:
            continue
        if fields[6].strip() not in {"UPLOADED", "PENDING"}:
            continue
        if fields[6].strip() == "UPLOADED":
            return parse_log_datetime(fields[0].strip())
    return None


def parse_log_datetime(value: str) -> datetime:
    match = re.match(
        r"^(\d{2})-([A-Za-z]{3})-(\d{4}) (\d{2}):(\d{2}):(\d{2}) (EDT|EST)$",
        value,
    )
    if not match:
        raise ValueError(f"Invalid Eastern cutoff in log: {value!r}")

    day, month_name, year, hour, minute, second, zone = match.groups()
    month = {
        "JAN": 1,
        "FEB": 2,
        "MAR": 3,
        "APR": 4,
        "MAY": 5,
        "JUN": 6,
        "JUL": 7,
        "AUG": 8,
        "SEP": 9,
        "OCT": 10,
        "NOV": 11,
        "DEC": 12,
    }[month_name.upper()]
    return datetime(
        int(year),
        month,
        int(day),
        int(hour),
        int(minute),
        int(second),
        tzinfo=TORONTO,
    )


def find_export_files(
    sanctions_dir: Path,
    alternate_dirs: list[Path],
) -> list[Path]:
    directories = [sanctions_dir, *alternate_dirs]
    matches = []
    for directory in directories:
        if directory.exists():
            matches.extend(
                path for path in directory.iterdir()
                if path.is_file() and EXPORT_PATTERN.match(path.name)
            )
    unique_matches = {path.resolve(): path for path in matches}
    return sorted(
        unique_matches.values(),
        key=lambda path: path.stat().st_mtime,
        reverse=True,
    )


def confirm(message: str, yes: bool) -> bool:
    if yes:
        return True
    return input(f"{message} [y/N]: ").strip().lower() in {"y", "yes"}


def extract_registrants(export_path: Path) -> list[tuple[str, str, str, datetime]]:
    workbook = load_workbook(export_path, read_only=True, data_only=True)
    registrants = []

    for sheet in workbook.worksheets:
        rows = sheet.iter_rows(values_only=True)
        try:
            headers = next(rows)
        except StopIteration:
            continue
        if not headers:
            continue

        header_positions = {
            str(header).strip(): index
            for index, header in enumerate(headers)
            if header is not None
        }
        required = (
            "Attendee First Name",
            "Attendee Last Name",
            "Attendee Email",
            "Order Date",
        )
        missing = [header for header in required if header not in header_positions]
        if missing:
            raise ValueError(
                f"Sheet {sheet.title!r} is missing required headers: "
                + ", ".join(missing)
            )

        for row in rows:
            values = {}
            for name in required:
                index = header_positions[name]
                values[name] = row[index] if index < len(row) else None

            if all(value is None or str(value).strip() == "" for value in values.values()):
                continue

            first = "" if values["Attendee First Name"] is None else str(values["Attendee First Name"]).strip()
            last = "" if values["Attendee Last Name"] is None else str(values["Attendee Last Name"]).strip()
            email = "" if values["Attendee Email"] is None else str(values["Attendee Email"]).strip()

            for field_name, field_value in (
                ("first name", first),
                ("last name", last),
                ("email", email),
            ):
                if ";" in field_value:
                    raise ValueError(
                        f"Semicolon found in {field_name} on sheet {sheet.title!r}; "
                        "refusing to create an ambiguous upload file."
                    )
            try:
                registration_date = parse_registration_date(values["Order Date"])
            except (TypeError, ValueError) as error:
                raise ValueError(
                    f"Invalid registration date on sheet {sheet.title!r}: "
                    f"{values['Order Date']!r}"
                ) from error

            registrants.append((last, first, email, registration_date))

    workbook.close()
    return registrants


def ensure_log(log_path: Path) -> None:
    log_path.parent.mkdir(parents=True, exist_ok=True)
    if not log_path.exists():
        log_path.write_text(LOG_HEADER + "\n", encoding="utf-8")


def append_log(
    log_path: Path,
    cutoff: datetime,
    source_path: Path,
    registrant_count: int,
    included_count: int,
    upload_path: Path,
    status: str,
) -> None:
    match = EXPORT_PATTERN.match(source_path.name)
    source_id = match.group(1) if match else ""
    fields = [
        format_eastern(cutoff),
        source_path.name,
        source_id,
        str(registrant_count),
        str(included_count),
        str(upload_path),
        status,
    ]
    with log_path.open("a", encoding="utf-8") as log_file:
        log_file.write("|".join(fields) + "\n")


def remove_pending_log_line(log_path: Path) -> bool:
    if not log_path.exists():
        return False
    lines = log_path.read_text(encoding="utf-8").splitlines()
    for index in range(len(lines) - 1, -1, -1):
        fields = lines[index].split("|")
        if len(fields) >= 7 and fields[6].strip() == "PENDING":
            del lines[index]
            log_path.write_text("\n".join(lines) + ("\n" if lines else ""), encoding="utf-8")
            return True
    return False


def mark_pending_uploaded(log_path: Path) -> None:
    lines = log_path.read_text(encoding="utf-8").splitlines()
    for index in range(len(lines) - 1, -1, -1):
        fields = lines[index].split("|")
        if len(fields) >= 7 and fields[6].strip() == "PENDING":
            fields[6] = "UPLOADED"
            lines[index] = "|".join(fields)
            log_path.write_text("\n".join(lines) + "\n", encoding="utf-8")
            return


def main() -> int:
    args = parse_args()

    try:
        conference_id = get_conference_id()
    except ValueError as error:
        print(f"Error: {error}", file=sys.stderr)
        return 1

    output_dir = args.output_dir or Path(
        "/mnt/c/Users/wolf/OneDrive - UBC/Documents/committees/cace/2027/sanctions"
    )
    log_path = args.log or output_dir / "cace-2027-registrant-sanctions-check.log"

    if args.input:
        export_path = args.input
        if not export_path.exists():
            print(f"Error: export file does not exist: {export_path}", file=sys.stderr)
            return 1
    else:
        matches = find_export_files(output_dir, args.alternate_dir)
        if not matches:
            print("Error: no matching CACE-2027 registrant export found.", file=sys.stderr)
            return 1
        export_path = matches[0]
        export_match = EXPORT_PATTERN.match(export_path.name)
        source_id = export_match.group(1) if export_match else "unknown"
        mtime = datetime.fromtimestamp(export_path.stat().st_mtime).astimezone().strftime(
            "%Y-%m-%d %H:%M:%S %Z"
        )
        print(
            f"Found export {source_id!r}, modified {mtime}, "
            f"at {export_path}"
        )
        if not confirm("Use this export?", args.yes):
            print("Cancelled: no file was changed.", file=sys.stderr)
            return 1

    ensure_log(log_path)
    cutoff = parse_log_cutoff(log_path)
    if cutoff is not None:
        print(f"Latest uploaded registrant cutoff: {format_eastern(cutoff)}")
        if not confirm("Proceed with registrants newer than this cutoff?", args.yes):
            print("Cancelled: no file was changed.", file=sys.stderr)
            return 1
    else:
        print("No uploaded registrant cutoff was found.")
        if not confirm("Proceed from the beginning of the export?", args.yes):
            print("Cancelled: no file was changed.", file=sys.stderr)
            return 1

    try:
        registrants = extract_registrants(export_path)
    except (OSError, ValueError) as error:
        print(f"Error: {error}", file=sys.stderr)
        return 1

    recent = [
        registrant for registrant in registrants
        if cutoff is None or registrant[3] > cutoff
    ]
    if not recent:
        print(
            f"The registrant file contains {len(registrants)} record(s), "
            "but none are newer than the log cutoff."
        )
        return 0

    latest = max(registrant[3] for registrant in recent)
    timestamp = eastern_now()
    upload_name = (
        f"cace-2027-registrant-upload-file-"
        f"{timestamp.year:04d}-{timestamp.month:02d}-{timestamp.day:02d}-"
        f"{timestamp.hour:02d}-{timestamp.minute:02d}-{timestamp.second:02d}.txt"
    )
    output_dir.mkdir(parents=True, exist_ok=True)
    upload_path = output_dir / upload_name

    lines = [
        f"{last};{first};{email};{conference_id};{format_eastern(registration_date)}"
        for last, first, email, registration_date in recent
    ]
    upload_path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    append_log(
        log_path,
        latest,
        export_path,
        len(registrants),
        len(recent),
        upload_path,
        "PENDING",
    )

    print(
        f"The registrant file contained {len(registrants)} record(s); "
        f"{len(recent)} were recent enough to include."
    )
    print(f"A PENDING log entry was written with cutoff {format_eastern(latest)}.")
    print(
        f"Upload file: {upload_path}\n"
        "Open https://files.acm.org/u/conference-registration-files and upload the file."
    )

    uploaded = confirm("Did the upload complete successfully?", args.yes)
    if uploaded:
        mark_pending_uploaded(log_path)
        print(
            f"The log entry for {format_eastern(latest)} is now UPLOADED."
        )
    else:
        removed = remove_pending_log_line(log_path)
        if removed:
            print(
                "The PENDING log line was deleted. The upload file remains available "
                "and you can run the action again."
            )
        else:
            print("No PENDING log line was found to remove.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
