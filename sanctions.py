#!/usr/bin/env python3

import argparse
import json
import os
import re
import sys
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

from registration_mechanisms import MECHANISMS, get_mechanism


TORONTO = ZoneInfo("America/Toronto")
LOG_HEADER = (
    "Eastern cutoff|Source file|Source date or ID|Registrant count|"
    "Included count|Upload file|Status"
)


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Create an ACM conference sanctions upload file."
    )
    parser.add_argument(
        "--config",
        type=Path,
        help="JSON configuration file; explicit command-line options override it",
    )
    parser.add_argument(
        "--init-config",
        type=Path,
        metavar="PATH",
        help="Interactively create a reusable JSON configuration file",
    )
    parser.add_argument("--input", type=Path, help="Registrant export .xlsx file")
    parser.add_argument(
        "--registration-mechanism",
        choices=sorted(MECHANISMS),
        help="Registration-system file mechanism to use",
    )
    parser.add_argument(
        "--output-dir",
        type=Path,
        help="Sanctions directory for upload files and the log",
    )
    parser.add_argument(
        "--alternate-dir",
        type=Path,
        action="append",
        default=None,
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
    parser.add_argument(
        "--yes",
        action="store_true",
        default=None,
        help=(
            "Skip source-file and cutoff confirmations "
            "(upload confirmation is always required)"
        ),
    )
    return parser.parse_args(argv)


def load_config(config_path: Path) -> dict[str, object]:
    try:
        config = json.loads(config_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as error:
        raise ValueError(f"Unable to read config {config_path}: {error}") from error
    if not isinstance(config, dict):
        raise ValueError(f"Config {config_path} must contain a JSON object.")

    if "conference_id" in config:
        raise ValueError(
            "Do not put the conference ID in the config; use conference_id_env."
        )
    allowed = {
        "registration_mechanism",
        "input",
        "output_dir",
        "alternate_dirs",
        "log",
        "yes",
        "conference_id_env",
    }
    unknown = set(config) - allowed
    if unknown:
        raise ValueError(
            "Unknown config option(s): " + ", ".join(sorted(unknown))
        )
    for key in ("input", "output_dir", "log"):
        value = config.get(key)
        if value is not None and not isinstance(value, str):
            raise ValueError(f"Config option {key!r} must be a path string or null.")
        if value is not None:
            path = Path(value).expanduser()
            config[key] = str(
                path if path.is_absolute() else (config_path.parent / path).resolve()
            )
    alternate_dirs = config.get("alternate_dirs", [])
    if not isinstance(alternate_dirs, list) or not all(
        isinstance(path, str) for path in alternate_dirs
    ):
        raise ValueError("Config option 'alternate_dirs' must be a list of path strings.")
    config["alternate_dirs"] = [
        str(
            path if path.is_absolute() else (config_path.parent / path).resolve()
        )
        for path in (Path(value).expanduser() for value in alternate_dirs)
    ]
    if not isinstance(config.get("yes", False), bool):
        raise ValueError("Config option 'yes' must be true or false.")
    env_name = config.get("conference_id_env", "CACE_CONFERENCE_ID")
    if not isinstance(env_name, str) or not env_name.strip():
        raise ValueError("Config option 'conference_id_env' must be a non-empty string.")
    config["conference_id_env"] = env_name.strip()
    return config


def build_config(args: argparse.Namespace) -> dict[str, object]:
    config: dict[str, object] = {}
    if args.config:
        config = load_config(args.config)

    overrides = {
        "registration_mechanism": args.registration_mechanism,
        "input": args.input,
        "output_dir": args.output_dir,
        "log": args.log,
        "yes": args.yes,
    }
    for key, value in overrides.items():
        if value is not None:
            config[key] = str(value) if isinstance(value, Path) else value
    if args.alternate_dir is not None:
        config["alternate_dirs"] = [str(path) for path in args.alternate_dir]

    config.setdefault("conference_id_env", "CACE_CONFERENCE_ID")
    config.setdefault("alternate_dirs", [])
    config.setdefault("input", None)
    config.setdefault("log", None)
    config.setdefault("yes", False)
    if "registration_mechanism" not in config:
        raise ValueError(
            "A registration mechanism is required; set it in the config or "
            "use --registration-mechanism."
        )
    if config["registration_mechanism"] not in MECHANISMS:
        raise ValueError(
            f"Unknown registration mechanism {config['registration_mechanism']!r}. "
            f"Available mechanisms: {', '.join(sorted(MECHANISMS))}"
        )
    if not config.get("output_dir"):
        config["output_dir"] = (
            "/mnt/c/Users/wolf/OneDrive - UBC/Documents/committees/"
            "cace/2027/sanctions"
        )
    return config


def create_config(config_path: Path) -> None:
    if config_path.exists():
        answer = input(f"{config_path} exists. Replace it? [y/N]: ").strip().lower()
        if answer not in {"y", "yes"}:
            raise ValueError("Config creation cancelled.")

    available = sorted(MECHANISMS)
    default_mechanism = "cs-can-xlsx" if "cs-can-xlsx" in MECHANISMS else available[0]
    mechanism = input(
        f"Registration mechanism [{default_mechanism}]: "
    ).strip() or default_mechanism
    if mechanism not in MECHANISMS:
        raise ValueError(
            f"Unknown registration mechanism {mechanism!r}. "
            f"Available mechanisms: {', '.join(available)}"
        )

    default_output = (
        "/mnt/c/Users/wolf/OneDrive - UBC/Documents/committees/"
        "cace/2027/sanctions"
    )
    output_dir = input(f"Sanctions/output directory [{default_output}]: ").strip()
    if not output_dir:
        output_dir = default_output

    print(
        "Optional alternate directories to search for source files. "
        "Enter one path per line; leave blank when finished."
    )
    alternate_dirs = []
    while True:
        path = input("Alternate directory: ").strip()
        if not path:
            break
        alternate_dirs.append(path)

    input_path = input("Fixed input file (blank to discover newest): ").strip()
    log_path = input("Log file (blank for default in output directory): ").strip()
    env_name = input("Environment variable for conference ID [CACE_CONFERENCE_ID]: ").strip()
    if not env_name:
        env_name = "CACE_CONFERENCE_ID"

    config = {
        "registration_mechanism": mechanism,
        "input": input_path or None,
        "output_dir": output_dir,
        "alternate_dirs": alternate_dirs,
        "log": log_path or None,
        "yes": False,
        "conference_id_env": env_name,
    }
    config_path.parent.mkdir(parents=True, exist_ok=True)
    descriptor = os.open(config_path, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(descriptor, "w", encoding="utf-8") as config_file:
        json.dump(config, config_file, indent=2)
        config_file.write("\n")
    config_path.chmod(0o600)
    print(f"Created reusable config at {config_path} (permissions set to 0600).")
    print(
        f"Provide the conference ID through the {env_name} environment variable; "
        "it is not stored in the config."
    )


def get_conference_id(environment_name: str) -> str:
    conference_id = os.environ.get(environment_name, "").strip()
    if not conference_id:
        raise ValueError(
            f"Set {environment_name} in the environment using your approved "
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
    mechanism_name: str,
) -> list[Path]:
    mechanism = get_mechanism(mechanism_name)
    directories = [sanctions_dir, *alternate_dirs]
    matches = []
    for directory in directories:
        if directory.exists():
            matches.extend(
                path for path in directory.iterdir()
                if path.is_file() and mechanism.filename_pattern.match(path.name)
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


def extract_registrants(
    export_path: Path,
    mechanism_name: str,
) -> list[tuple[str, str, str, datetime]]:
    mechanism = get_mechanism(mechanism_name)
    registrants = mechanism.extract_registrants(export_path)
    for last, first, email, _ in registrants:
        for field_name, field_value in (
            ("last name", last),
            ("first name", first),
            ("email", email),
        ):
            if ";" in field_value:
                raise ValueError(
                    f"Semicolon found in {field_name}; refusing to create "
                    "an ambiguous upload file."
                )
    return registrants


def ensure_log(log_path: Path) -> None:
    log_path.parent.mkdir(parents=True, exist_ok=True)
    if not log_path.exists() or log_path.stat().st_size == 0:
        log_path.write_text(LOG_HEADER + "\n", encoding="utf-8")


def append_log(
    log_path: Path,
    cutoff: datetime,
    source_path: Path,
    mechanism_name: str,
    registrant_count: int,
    included_count: int,
    upload_path: Path,
    status: str,
) -> None:
    match = get_mechanism(mechanism_name).filename_pattern.match(source_path.name)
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

    if args.init_config:
        try:
            create_config(args.init_config)
        except (EOFError, OSError, ValueError) as error:
            print(f"Error: {error}", file=sys.stderr)
            return 1
        return 0

    try:
        config = build_config(args)
        conference_id = get_conference_id(str(config["conference_id_env"]))
    except ValueError as error:
        print(f"Error: {error}", file=sys.stderr)
        return 1

    registration_mechanism = str(config["registration_mechanism"])
    input_path = Path(str(config["input"])) if config["input"] else None
    output_dir = Path(str(config["output_dir"]))
    alternate_dirs = [Path(path) for path in config["alternate_dirs"]]
    log_path = (
        Path(str(config["log"]))
        if config["log"]
        else output_dir / "cace-2027-registrant-sanctions-check.log"
    )
    skip_confirmations = bool(config["yes"])

    if input_path:
        export_path = input_path
        if not export_path.exists():
            print(f"Error: export file does not exist: {export_path}", file=sys.stderr)
            return 1
        if not get_mechanism(
            registration_mechanism
        ).filename_pattern.match(export_path.name):
            print(
                f"Error: {export_path.name!r} does not match the filename pattern "
                f"for {registration_mechanism}.",
                file=sys.stderr,
            )
            return 1
    else:
        matches = find_export_files(
            output_dir,
            alternate_dirs,
            registration_mechanism,
        )
        if not matches:
            print(
                f"Error: no matching {registration_mechanism} export found.",
                file=sys.stderr,
            )
            return 1
        export_path = matches[0]
        export_match = get_mechanism(
            registration_mechanism
        ).filename_pattern.match(export_path.name)
        source_id = export_match.group(1) if export_match else "unknown"
        mtime = datetime.fromtimestamp(export_path.stat().st_mtime).astimezone().strftime(
            "%Y-%m-%d %H:%M:%S %Z"
        )
        print(
            f"Found export {source_id!r}, modified {mtime}, "
            f"at {export_path}"
        )
        if not confirm("Use this export?", skip_confirmations):
            print("Cancelled: no file was changed.", file=sys.stderr)
            return 1

    ensure_log(log_path)
    cutoff = parse_log_cutoff(log_path)
    if cutoff is not None:
        print(f"Latest uploaded registrant cutoff: {format_eastern(cutoff)}")
        if not confirm("Proceed with registrants newer than this cutoff?", skip_confirmations):
            print("Cancelled: no file was changed.", file=sys.stderr)
            return 1
    else:
        print("No uploaded registrant cutoff was found.")
        if not confirm("Proceed from the beginning of the export?", skip_confirmations):
            print("Cancelled: no file was changed.", file=sys.stderr)
            return 1

    try:
        registrants = extract_registrants(
            export_path,
            registration_mechanism,
        )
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
        registration_mechanism,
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

    uploaded = confirm("Did the upload complete successfully?", False)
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
