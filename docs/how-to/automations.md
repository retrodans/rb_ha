# Automation Examples

Examples of using Fenix V24 sensors in Home Assistant automations.

## Hold a Room at Its Eco Temperature for the Day

`fenix_v24.set_manual` switches a zone to Manual at one of its own programme
temperatures (`preset: comfort | eco | boost`, as set in the Fenix app) or at a
given `temperature` in °C. Select **Auto** on the mode select to return the zone to its schedule.

```yaml
automation:
  - alias: "Dans Office: not in use today"
    trigger:
      - platform: time
        at: "00:00:00"
    condition:
      - condition: state
        entity_id: calendar.dans_office_away
        state: "on"
    action:
      - service: fenix_v24.set_manual
        target:
          entity_id: select.fenix_dans_office_mode
        data:
          preset: eco

  - alias: "Dans Office: back to schedule"
    trigger:
      - platform: time
        at: "23:59:00"
    action:
      - service: select.select_option
        target:
          entity_id: select.fenix_dans_office_mode
        data:
          option: Auto
```

Each mode select also has attributes for the zone's temperatures
(`comfort_temperature`, `eco_temperature`, `boost_temperature`,
`manual_temperature`, `antifreeze_temperature`), `heating`, `rated_power` (the heater's rated watts), `schedule_level`
(the programme level right now) and `schedule` (the decoded weekly programme).

## Alert When Room is Off and Cold

```yaml
automation:
  - alias: "Alert: Bedroom Off and Cold"
    trigger:
      - platform: numeric_state
        entity_id: sensor.fenix_main_bedroom_temperature
        below: 16
    condition:
      - condition: state
        entity_id: sensor.fenix_main_bedroom_mode
        state: "Off"
    action:
      - service: notify.mobile_app
        data:
          message: >
            Main Bedroom is off and getting cold
            ({{ states('sensor.fenix_main_bedroom_temperature') }}°C)
```

## Notify on Mode Change

```yaml
automation:
  - alias: "Living Room Mode Changed"
    trigger:
      - platform: state
        entity_id: sensor.fenix_living_room_mode
    action:
      - service: notify.mobile_app
        data:
          message: >
            Living Room heating changed from
            {{ trigger.from_state.state }} to {{ trigger.to_state.state }}
```

## Conditional Card - Show Warning if Off

```yaml
type: conditional
conditions:
  - entity: sensor.fenix_living_room_mode
    state: "Off"
card:
  type: markdown
  content: "Living Room heating is OFF"
```

## Dashboard: Mode Status Grid

```yaml
type: grid
cards:
  - type: entity
    entity: sensor.fenix_living_room_mode
    name: Living Room
  - type: entity
    entity: sensor.fenix_kitchen_mode
    name: Kitchen
  - type: entity
    entity: sensor.fenix_main_bedroom_mode
    name: Bedroom
  - type: entity
    entity: sensor.fenix_dans_office_mode
    name: Dans Office
columns: 2
```

## Dashboard: Temperature and Mode Together

```yaml
type: entities
entities:
  - entity: sensor.fenix_living_room_temperature
  - entity: sensor.fenix_living_room_mode
  - entity: sensor.fenix_kitchen_temperature
  - entity: sensor.fenix_kitchen_mode
```
