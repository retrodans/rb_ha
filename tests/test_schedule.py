"""Tests for temperature conversion, programme decoding and mode mappings.

Programme fixtures are real values read from the live API on 2026-11-28
(see docs/reference/modes.md).
"""
import importlib.util
from pathlib import Path

import pytest

INTEGRATION = Path(__file__).resolve().parent.parent / "custom_components" / "fenix_v24"


def _load(name: str):
    """Load a module from the integration by path, under a unique name.

    Plain `import const` would clash with fenix_v24_standalone/const.py, which
    test_api.py puts on sys.path.
    """
    spec = importlib.util.spec_from_file_location(f"fenix_v24_{name}", INTEGRATION / f"{name}.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


schedule = _load("schedule")
const = _load("const")
api_to_celsius = schedule.api_to_celsius
celsius_to_api = schedule.celsius_to_api
decode_programme = schedule.decode_programme
level_at = schedule.level_at

ECO_DAY = "0" * 48
# Dans Office, Tue-Thu: eco, comfort 00:30-04:30, boost 04:30-14:00, comfort 14:00-16:00, eco
OFFICE_DAY = "055555555FFFFFFFFFFFFFFFFFFF55550000000000000000"
DANS_OFFICE = ECO_DAY + OFFICE_DAY * 3 + ECO_DAY * 3
# Thea's Room day, which includes mid-slot changes ("1", "4" and "D")
THEAS_DAY = "000000001555555540000000000000005555" + "5FFFD5000000"


@pytest.mark.unit
class TestTemperatureConversion:
    @pytest.mark.parametrize("celsius, raw", [
        (5.0, "410"), (10.5, "509"), (15.0, "590"), (18.0, "644"), (21.0, "698"),
    ])
    def test_round_trip(self, celsius, raw):
        assert celsius_to_api(celsius) == raw
        assert api_to_celsius(raw) == celsius

    def test_bad_values(self):
        assert api_to_celsius(None) is None
        assert api_to_celsius("") is None
        assert api_to_celsius("abc") is None


@pytest.mark.unit
class TestDecodeProgramme:
    def test_fixture_lengths(self):
        assert len(OFFICE_DAY) == 48
        assert len(THEAS_DAY) == 48
        assert len(DANS_OFFICE) == 336

    def test_office_tuesday_matches_app(self):
        tuesday = decode_programme(DANS_OFFICE)["tuesday"]
        assert tuesday == [
            {"start": "00:00", "end": "00:30", "level": "eco"},
            {"start": "00:30", "end": "04:30", "level": "comfort"},
            {"start": "04:30", "end": "14:00", "level": "boost"},
            {"start": "14:00", "end": "16:00", "level": "comfort"},
            {"start": "16:00", "end": "24:00", "level": "eco"},
        ]

    def test_eco_day_is_one_period(self):
        decoded = decode_programme(DANS_OFFICE)
        for day in ("monday", "friday", "saturday", "sunday"):
            assert decoded[day] == [{"start": "00:00", "end": "24:00", "level": "eco"}]

    def test_quarter_hour_changes(self):
        monday = decode_programme(THEAS_DAY * 7)["monday"]
        assert monday[:3] == [
            {"start": "00:00", "end": "04:15", "level": "eco"},
            {"start": "04:15", "end": "08:15", "level": "comfort"},
            {"start": "08:15", "end": "16:00", "level": "eco"},
        ]
        # "D" = boost then comfort
        assert {"start": "18:30", "end": "20:15", "level": "boost"} in monday
        assert {"start": "20:15", "end": "21:00", "level": "comfort"} in monday

    @pytest.mark.parametrize("bad", [None, "", "0" * 335, "Z" * 336, 123])
    def test_invalid_programme(self, bad):
        assert decode_programme(bad) is None


@pytest.mark.unit
class TestLevelAt:
    @pytest.mark.parametrize("weekday, hour, minute, expected", [
        (1, 0, 15, "eco"),
        (1, 0, 30, "comfort"),
        (1, 10, 0, "boost"),
        (1, 15, 59, "comfort"),
        (1, 16, 0, "eco"),
        (5, 10, 0, "eco"),  # Saturday
        (3, 23, 59, "eco"),
    ])
    def test_dans_office(self, weekday, hour, minute, expected):
        assert level_at(DANS_OFFICE, weekday, hour, minute) == expected

    def test_invalid(self):
        assert level_at(None, 0, 0, 0) is None
        assert level_at("0" * 10, 0, 0, 0) is None


@pytest.mark.unit
class TestModeMappings:
    def test_all_programme_values_read_as_auto(self):
        # comfort, eco and boost periods of the programme
        assert const.MODE_MAPPINGS["8"] == "Auto"
        assert const.MODE_MAPPINGS["11"] == "Auto"
        assert const.MODE_MAPPINGS["16"] == "Auto"

    def test_manual_is_15_not_0(self):
        assert const.MODE_MAPPINGS["15"] == "Manual"
        assert const.MODE_NAME_TO_VALUE["Manual"] == "15"
        assert "0" not in const.MODE_MAPPINGS

    def test_push_values(self):
        assert const.MODE_NAME_TO_VALUE == {
            "Manual": "15", "Off": "1", "Antifreeze": "2", "Auto": "8",
        }

    def test_presets_point_at_level_fields(self):
        assert const.PRESET_FIELDS == {
            "comfort": "consigne_confort",
            "eco": "consigne_eco",
            "boost": "consigne_boost",
        }
