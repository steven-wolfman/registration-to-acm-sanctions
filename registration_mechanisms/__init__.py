from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from re import Pattern
from typing import Callable

from . import cs_can_xlsx


Registrant = tuple[str, str, str, datetime]
Extractor = Callable[[Path], list[Registrant]]


@dataclass(frozen=True)
class RegistrationMechanism:
    name: str
    filename_pattern: Pattern[str]
    extract_registrants: Extractor


MECHANISMS = {
    cs_can_xlsx.MECHANISM_NAME: RegistrationMechanism(
        name=cs_can_xlsx.MECHANISM_NAME,
        filename_pattern=cs_can_xlsx.FILENAME_PATTERN,
        extract_registrants=cs_can_xlsx.extract_registrants,
    ),
}


def get_mechanism(name: str) -> RegistrationMechanism:
    try:
        return MECHANISMS[name]
    except KeyError as error:
        available = ", ".join(sorted(MECHANISMS))
        raise ValueError(
            f"Unknown registration mechanism {name!r}. Available mechanisms: {available}"
        ) from error
