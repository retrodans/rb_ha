# Operating Modes Reference

## Mode Values

Confirmed on 2026-11-28 against Dan's Office (`C001-000`), by changing modes in the
Fenix app and reading `/smarthome/read/`, and by pushing modes with
`tools/fenix_probe.py` and checking the app.

| Raw value | App mode | Reported or pushed | Behaviour |
|-----------|----------|--------------------|-----------|
| 1         | Off | both | Heating disabled |
| 2         | Antifreeze (icicle) | both | Holds `consigne_hg` (5°C) |
| 8         | Program (clock) | **push this** to follow the schedule; reported during a comfort period | Follows `programme` |
| 11        | Program (clock) | reported only, during an eco period (pushing `8` reads back as `11`) | Follows `programme` |
| 16        | Program (clock) | reported only, during a boost period (seen 2026-11-30, Shivs Office) | Follows `programme` |
| 15        | Manual (hand) | both | Holds `consigne_manuel`. Push `consigne_manuel` in the same request to set the temperature |
| 0         | ? | sent by the integration's "Manual" option | **Not** the app's Manual. Effect unconfirmed, possibly forced comfort |
| 13        | ? | not seen | Unknown |

So any code that reads modes must treat `8`, `11` and `16` as "Auto", as the
integration's `MODE_MAPPINGS` does. Manual is `15`; the integration never sends `0`.

## Schedule levels

The program switches between three temperatures, shown under the clock in the app.
None of them is a mode in its own right:

| App | Field | Example (Dans Office) |
|-----|-------|------------------------|
| Comfort (sun) | `consigne_confort` | 15.0°C |
| Eco (moon) | `consigne_eco` | 10.5°C |
| Booster | `consigne_boost` | 18.0°C |

There is no separate "override" mode in the app: the booster is only a level within the schedule.

## Programme encoding

`programme` is 336 hex characters: 7 days (Monday first) × 48 half-hour slots.
Each hex digit packs two 15-minute periods of 2 bits each, with the high bits first:
`0` = eco, `1` = comfort, `3` = booster. So `5` is comfort for the whole half hour,
`F` is booster for the whole half hour, and `4` is comfort followed by eco.

Example: Dans Office, Tuesday: `0 55555555 FFFFFFFFFFFFFFFFFFF 5555 0…` means eco until 00:30,
comfort 00:30–04:30, booster 04:30–14:00, comfort 14:00–16:00, then eco.

## House-level fields

`/smarthome/read/` also returns `holiday_mode`, `holiday_start` and `holiday_end`
(unused here, untested), `general_mode` and `modes`.

## Mode Sensor Entity Names

Each zone creates a mode sensor:

| Zone                | Entity ID                                |
|--------------------|------------------------------------------|
| Dans Office        | `sensor.fenix_dans_office_mode`          |
| Upstairs Hall      | `sensor.fenix_upstairs_hall_mode`        |
| Theas Room         | `sensor.fenix_theas_room_mode`          |
| Kitchen            | `sensor.fenix_kitchen_mode`             |
| Shivs Office       | `sensor.fenix_shivs_office_mode`        |
| Living Room        | `sensor.fenix_living_room_mode`         |
| Main Bedroom       | `sensor.fenix_main_bedroom_mode`        |
| Downstairs Hallway | `sensor.fenix_downstairs_hallway_mode`   |

## Mode Sensor Attributes

Each mode sensor exposes:

- `raw_mode` - The numeric mode value from the API (e.g. `11`)
- `device_id` - The device ID for this zone (e.g. `C006-005`)

Access in templates:
```yaml
{{ state_attr('sensor.fenix_living_room_mode', 'raw_mode') }}
{{ state_attr('sensor.fenix_living_room_mode', 'device_id') }}
```

## Temperature Conversion

The API uses tenths of degrees Fahrenheit.

### API value to Celsius

```
celsius = (api_value / 10 - 32) * 5 / 9
```

Example: `689` → 68.9°F → 20.5°C

### Celsius to API value

```
api_value = ((celsius * 9/5) + 32) * 10
```

### Common Temperature Values

| Celsius | Fahrenheit | API Value |
|---------|-----------|-----------|
| 5°C     | 41.0°F    | 410       |
| 16°C    | 60.8°F    | 608       |
| 18°C    | 64.4°F    | 644       |
| 19°C    | 66.2°F    | 662       |
| 20°C    | 68.0°F    | 680       |
| 21°C    | 69.8°F    | 698       |
| 22°C    | 71.6°F    | 716       |
| 23°C    | 73.4°F    | 734       |

## Zone Device IDs

| Zone                | Device ID  |
|--------------------|------------|
| Dans Office        | C001-000   |
| Upstairs Hall      | C002-001   |
| Theas Room         | C003-002   |
| Kitchen            | C004-003   |
| Shivs Office       | C005-004   |
| Living Room        | C006-005   |
| Main Bedroom       | C007-006   |
| Downstairs Hallway | C008-007   |
