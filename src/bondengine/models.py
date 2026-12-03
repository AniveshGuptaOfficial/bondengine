"""Core domain models for the bond-pricing engine."""

from __future__ import annotations

from enum import Enum
from typing import Any

from .validation import UnknownConventionError


def _normalise_convention(value: str) -> str:
    """Normalise a convention name for case- and whitespace-insensitive lookup."""
    text = " ".join(value.strip().upper().replace("_", " ").split())
    return text.replace(" /", "/").replace("/ ", "/")


class Frequency(str, Enum):
    """Standard coupon-payment frequencies."""

    ANNUAL = "Annual"
    SEMIANNUAL = "Semi-Annual"
    QUARTERLY = "Quarterly"
    MONTHLY = "Monthly"

    def __str__(self) -> str:
        return self.value

    @property
    def periods_per_year(self) -> int:
        """Number of coupon periods in a full year."""
        return {
            Frequency.ANNUAL: 1,
            Frequency.SEMIANNUAL: 2,
            Frequency.QUARTERLY: 4,
            Frequency.MONTHLY: 12,
        }[self]

    @property
    def months(self) -> int:
        """Length of a regular coupon period in months."""
        return 12 // self.periods_per_year

    @classmethod
    def parse(cls, value: Any) -> Frequency:
        """Parse a coupon frequency name."""
        if isinstance(value, cls):
            return value
        if not isinstance(value, str):
            raise UnknownConventionError(
                f"unknown coupon frequency {value!r}; "
                f"accepted values: {', '.join(member.value for member in cls)}"
            )

        try:
            return _FREQUENCY_ALIASES[_normalise_convention(value)]
        except KeyError:
            raise UnknownConventionError(
                f"unknown coupon frequency {value!r}; "
                f"accepted values: {', '.join(member.value for member in cls)}"
            ) from None


_FREQUENCY_ALIASES: dict[str, Frequency] = {
    _normalise_convention(member.value): member for member in Frequency
}

_FREQUENCY_ALIASES.update(
    {
        "YEARLY": Frequency.ANNUAL,
        "1": Frequency.ANNUAL,
        "SEMIANNUAL": Frequency.SEMIANNUAL,
        "SEMI ANNUAL": Frequency.SEMIANNUAL,
        "2": Frequency.SEMIANNUAL,
        "QUARTER": Frequency.QUARTERLY,
        "4": Frequency.QUARTERLY,
        "12": Frequency.MONTHLY,
    }
)


class DayCount(str, Enum):
    """Supported day-count conventions.

    The 30/360 convention is the ISDA Bond Basis variant. The NASD/SIA
    end-of-February rules are deliberately not applied.
    """

    THIRTY_360_BOND = "30/360 Bond Basis"
    THIRTY_E_360 = "30E/360"
    ACT_360 = "ACT/360"
    ACT_365F = "ACT/365F"
    ACT_ACT_ISDA = "ACT/ACT ISDA"

    def __str__(self) -> str:
        return self.value

    @classmethod
    def parse(cls, value: Any) -> DayCount:
        """Parse a convention name into a :class:`DayCount` member.

        Parsing is case-insensitive and tolerant of surrounding whitespace,
        underscores, and spaces around the slash. A member passed directly is
        returned unchanged.
        """
        if isinstance(value, cls):
            return value
        if not isinstance(value, str):
            raise UnknownConventionError(
                f"unknown day-count convention {value!r}; "
                f"accepted values: {', '.join(member.value for member in cls)}"
            )

        try:
            return _ALIASES[_normalise_convention(value)]
        except KeyError:
            raise UnknownConventionError(
                f"unknown day-count convention {value!r}; "
                f"accepted values: {', '.join(member.value for member in cls)}"
            ) from None


_ALIASES: dict[str, DayCount] = {
    _normalise_convention(member.value): member for member in DayCount
}

_ALIASES.update(
    {
        "30/360": DayCount.THIRTY_360_BOND,
        "BOND BASIS": DayCount.THIRTY_360_BOND,
        "30/360 BOND": DayCount.THIRTY_360_BOND,
        "30U/360": DayCount.THIRTY_360_BOND,
        "30US/360": DayCount.THIRTY_360_BOND,
        "30/360 US": DayCount.THIRTY_360_BOND,
        "30E360": DayCount.THIRTY_E_360,
        "EUROPEAN 30/360": DayCount.THIRTY_E_360,
        "30/360 EUROPEAN": DayCount.THIRTY_E_360,
        "ACTUAL/360": DayCount.ACT_360,
        "A/360": DayCount.ACT_360,
        "ACTUAL/365F": DayCount.ACT_365F,
        "ACTUAL/365": DayCount.ACT_365F,
        "ACT/365": DayCount.ACT_365F,
        "ACT365F": DayCount.ACT_365F,
        "A/365": DayCount.ACT_365F,
        "A/365F": DayCount.ACT_365F,
        "ACTUAL/ACTUAL ISDA": DayCount.ACT_ACT_ISDA,
        "ACT/ACT": DayCount.ACT_ACT_ISDA,
        "ACTACT ISDA": DayCount.ACT_ACT_ISDA,
        "ACT/ACT (ISDA)": DayCount.ACT_ACT_ISDA,
    }
)
