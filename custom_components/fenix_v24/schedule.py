"""Pure helpers for Fenix V24 temperatures and weekly programmes.

No Home Assistant imports, so these can be unit-tested directly.

Temperatures: the API uses tenths of degrees Fahrenheit (e.g. "590" = 59.0°F = 15.0°C).

Programme: a 336-character hex string, 7 days (Monday first) x 48 half-hour
slots. Each hex digit packs two 15-minute periods of 2 bits each, high bits
first: 0 = eco, 1 = comfort, 3 = boost. See docs/reference/modes.md.
"""
from __future__ import annotations

DAYS = ("monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday")
LEVELS = {0: "eco", 1: "comfort", 3: "boost"}

_SLOTS_PER_DAY = 48
_QUARTERS_PER_DAY = 96


def api_to_celsius(raw) -> float | None:
    """Convert an API temperature (tenths of °F) to °C, rounded to 0.1."""
    try:
        return round((float(raw) / 10 - 32) * 5 / 9, 1)
    except (TypeError, ValueError):
        return None


def celsius_to_api(celsius: float) -> str:
    """Convert °C to an API temperature string (tenths of °F)."""
    return str(round(((float(celsius) * 9 / 5) + 32) * 10))


def _quarters(day_hex: str) -> list[str]:
    """Expand one day's 48 hex digits into 96 quarter-hour level names."""
    levels = []
    for digit in day_hex:
        value = int(digit, 16)
        for bits in (value >> 2, value & 0b11):
            levels.append(LEVELS.get(bits, "unknown"))
    return levels


def _hhmm(quarter: int) -> str:
    minutes = quarter * 15
    return f"{minutes // 60:02d}:{minutes % 60:02d}"


def decode_programme(programme: str | None) -> dict[str, list[dict[str, str]]] | None:
    """Decode a programme into merged periods per day.

    Returns e.g. {"tuesday": [{"start": "00:00", "end": "00:30", "level": "eco"}, ...]},
    with "end" of the last period as "24:00". Returns None if the string is not
    a valid 336-character hex programme.
    """
    if not isinstance(programme, str) or len(programme) != len(DAYS) * _SLOTS_PER_DAY:
        return None
    try:
        int(programme, 16)
    except ValueError:
        return None

    result: dict[str, list[dict[str, str]]] = {}
    for i, day in enumerate(DAYS):
        quarters = _quarters(programme[i * _SLOTS_PER_DAY:(i + 1) * _SLOTS_PER_DAY])
        periods: list[dict[str, str]] = []
        start = 0
        for q in range(1, _QUARTERS_PER_DAY + 1):
            if q == _QUARTERS_PER_DAY or quarters[q] != quarters[start]:
                periods.append({
                    "start": _hhmm(start),
                    "end": "24:00" if q == _QUARTERS_PER_DAY else _hhmm(q),
                    "level": quarters[start],
                })
                start = q
        result[day] = periods
    return result


def level_at(programme: str | None, weekday: int, hour: int, minute: int) -> str | None:
    """Return the programme level ("eco", "comfort", "boost") at a given time.

    weekday follows Python's datetime.weekday(): Monday = 0.
    """
    if not isinstance(programme, str) or len(programme) != len(DAYS) * _SLOTS_PER_DAY:
        return None
    try:
        day_hex = programme[weekday * _SLOTS_PER_DAY:(weekday + 1) * _SLOTS_PER_DAY]
        return _quarters(day_hex)[(hour * 60 + minute) // 15]
    except (ValueError, IndexError):
        return None
