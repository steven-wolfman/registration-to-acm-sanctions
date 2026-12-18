import re
from datetime import datetime
from pathlib import Path

from openpyxl import load_workbook

from .common import parse_registration_date


MECHANISM_NAME = "cs-can-xlsx"
FILENAME_PATTERN = re.compile(
    r"^CACE-2027-registrants-(.+)-full-export\.xlsx$",
    re.IGNORECASE,
)


def extract_registrants(
    export_path: Path,
) -> list[tuple[str, str, str, datetime]]:
    workbook = load_workbook(export_path, read_only=True, data_only=True)
    registrants = []

    try:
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

            for row_number, row in enumerate(rows, start=2):
                values = {}
                for name in required:
                    index = header_positions[name]
                    values[name] = row[index] if index < len(row) else None

                if all(
                    value is None or str(value).strip() == ""
                    for value in values.values()
                ):
                    continue

                first = (
                    ""
                    if values["Attendee First Name"] is None
                    else str(values["Attendee First Name"]).strip()
                )
                last = (
                    ""
                    if values["Attendee Last Name"] is None
                    else str(values["Attendee Last Name"]).strip()
                )
                email = (
                    ""
                    if values["Attendee Email"] is None
                    else str(values["Attendee Email"]).strip()
                )
                missing_values = [
                    name
                    for name, value in (
                        ("Attendee First Name", first),
                        ("Attendee Last Name", last),
                        ("Attendee Email", email),
                    )
                    if not value
                ]
                if missing_values:
                    raise ValueError(
                        f"Sheet {sheet.title!r}, row {row_number} is missing "
                        + ", ".join(missing_values)
                    )

                try:
                    registration_date = parse_registration_date(values["Order Date"])
                except (TypeError, ValueError) as error:
                    raise ValueError(
                        f"Invalid registration date on sheet {sheet.title!r}: "
                        f"{values['Order Date']!r}"
                    ) from error

                registrants.append((last, first, email, registration_date))
    finally:
        workbook.close()

    return registrants
