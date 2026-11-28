#!/usr/bin/env python3
"""Probe the Fenix V24 API to confirm mode values and setpoint behaviour.

A throwaway test tool, kept separate from the integration. Standard library
only, so it runs with plain `python3` (no `requests` needed).

Credentials: rb_ha/config.json ({"email", "password", "smarthome_id"}, gitignored)
or env vars FENIX_EMAIL / FENIX_PASSWORD / FENIX_SMARTHOME_ID.

Read-only:
    python3 tools/fenix_probe.py dump --label clock
    python3 tools/fenix_probe.py dump --zone "Shivs Office" --label clock
    python3 tools/fenix_probe.py diff clock manual

Writes (print the payload, and only send it with --yes):
    python3 tools/fenix_probe.py set-mode --mode 0 --manual-c 10.5 --yes
    python3 tools/fenix_probe.py restore --yes

Snapshots are saved to rb_ha/archive/probe/ (gitignored).
"""
from __future__ import annotations

import argparse
import json
import os
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime
from pathlib import Path

# Mirrors custom_components/fenix_v24/const.py
TOKEN_ENDPOINT = (
    "https://auth.aks.mutualized.wattselectronics.com"
    "/realms/fenix/protocol/openid-connect/token"
)
API_BASE = "https://v24.fenixgroup.eu/api/v0.1/human"
CLIENT_ID = "app-front"
TIMEOUT = 15

KNOWN_MODES = {"0": "Manual", "1": "Off", "2": "Antifreeze", "8": "Auto"}
# Fields that hold tenths of °F and are worth showing in °C too
TEMP_HINTS = ("consigne", "temperature", "set_point", "temp")

REPO_ROOT = Path(__file__).resolve().parent.parent
SNAPSHOT_DIR = REPO_ROOT / "archive" / "probe"
DEFAULT_ZONE = "Dans Office"


# --- helpers ---------------------------------------------------------------

def api_to_c(raw) -> float | None:
    try:
        return round((float(raw) / 10 - 32) * 5 / 9, 1)
    except (TypeError, ValueError):
        return None


def c_to_api(celsius: float) -> str:
    return str(round(((celsius * 9 / 5) + 32) * 10))


def load_credentials() -> tuple[str, str, str]:
    env = (os.environ.get("FENIX_EMAIL"), os.environ.get("FENIX_PASSWORD"),
           os.environ.get("FENIX_SMARTHOME_ID"))
    if all(env):
        return env  # type: ignore[return-value]
    cfg_path = REPO_ROOT / "config.json"
    if not cfg_path.exists():
        sys.exit(f"No credentials: set FENIX_* env vars or create {cfg_path}")
    cfg = json.loads(cfg_path.read_text())
    try:
        return cfg["email"], cfg["password"], cfg["smarthome_id"]
    except KeyError as e:
        sys.exit(f"config.json is missing {e}")


def post(url: str, data: dict, token: str | None = None) -> dict:
    headers = {"Content-Type": "application/x-www-form-urlencoded"}
    if token:
        headers["Authorization"] = f"Bearer {token}"
    req = urllib.request.Request(
        url, data=urllib.parse.urlencode(data).encode(), headers=headers, method="POST"
    )
    try:
        with urllib.request.urlopen(req, timeout=TIMEOUT) as resp:
            body = resp.read().decode()
    except urllib.error.HTTPError as e:
        sys.exit(f"HTTP {e.code} from {url}: {e.read().decode()[:500]}")
    try:
        return json.loads(body)
    except json.JSONDecodeError:
        return {"_raw": body}


def authenticate(email: str, password: str) -> str:
    resp = post(TOKEN_ENDPOINT, {
        "grant_type": "password",
        "client_id": CLIENT_ID,
        "username": email,
        "password": password,
        "scope": "openid email profile",
    })
    if "access_token" not in resp:
        sys.exit("Authentication failed (no access_token in response)")
    return resp["access_token"]


def read_smarthome(token: str, smarthome_id: str) -> dict:
    return post(f"{API_BASE}/smarthome/read/",
                {"smarthome_id": smarthome_id, "lang": "en_GB"}, token)


def zones_of(read_resp: dict) -> list[dict]:
    zones = read_resp.get("data", {}).get("zones", [])
    return list(zones.values()) if isinstance(zones, dict) else list(zones)


def devices_of(zone: dict) -> list[dict]:
    devices = zone.get("devices", [])
    return list(devices.values()) if isinstance(devices, dict) else list(devices)


def find_zone(read_resp: dict, name: str) -> dict:
    zones = zones_of(read_resp)
    matches = [z for z in zones if name.lower() in str(z.get("zone_label", "")).lower()]
    if not matches:
        labels = ", ".join(str(z.get("zone_label")) for z in zones)
        sys.exit(f"No zone matching {name!r}. Zones: {labels}")
    if len(matches) > 1:
        sys.exit(f"{name!r} matches several zones: "
                 + ", ".join(str(z.get("zone_label")) for z in matches))
    return matches[0]


def fmt_value(key: str, value) -> str:
    if isinstance(value, (dict, list)):
        return json.dumps(value)
    text = str(value)
    if any(h in key.lower() for h in TEMP_HINTS):
        c = api_to_c(value)
        if c is not None and -30 < c < 60:
            text += f"  ({c}°C)"
    if key in ("nv_mode", "gv_mode"):
        text += f"  ({KNOWN_MODES.get(str(value), 'UNKNOWN')})"
    return text


def print_zone(zone: dict) -> None:
    print(f"\n=== {zone.get('zone_label')} ===")
    for k, v in sorted(zone.items()):
        if k != "devices":
            print(f"  zone.{k}: {fmt_value(k, v)}")
    for i, dev in enumerate(devices_of(zone)):
        print(f"  --- device {i}: {dev.get('id_device')} ---")
        width = max((len(k) for k in dev), default=0)
        for k, v in sorted(dev.items()):
            print(f"    {k.ljust(width)}  {fmt_value(k, v)}")


def save_snapshot(read_resp: dict, label: str) -> Path:
    SNAPSHOT_DIR.mkdir(parents=True, exist_ok=True)
    path = SNAPSHOT_DIR / f"{datetime.now():%Y%m%d-%H%M%S}_{label}.json"
    path.write_text(json.dumps(read_resp, indent=2, sort_keys=True))
    return path


def latest_snapshot(label: str) -> Path:
    found = sorted(SNAPSHOT_DIR.glob(f"*_{label}.json"))
    if not found:
        sys.exit(f"No snapshot labelled {label!r} in {SNAPSHOT_DIR}")
    return found[-1]


def flatten(read_resp: dict) -> dict[str, object]:
    flat: dict[str, object] = {}
    for zone in zones_of(read_resp):
        zl = zone.get("zone_label")
        for k, v in zone.items():
            if k != "devices":
                flat[f"{zl} | zone.{k}"] = v
        for dev in devices_of(zone):
            for k, v in dev.items():
                flat[f"{zl} | {dev.get('id_device')}.{k}"] = v
    return flat


# --- commands --------------------------------------------------------------

def session() -> tuple[str, str]:
    email, password, smarthome_id = load_credentials()
    return authenticate(email, password), smarthome_id


def cmd_dump(args) -> None:
    token, sid = session()
    resp = read_smarthome(token, sid)
    if args.all:
        for zone in zones_of(resp):
            print_zone(zone)
    else:
        print_zone(find_zone(resp, args.zone))
    print(f"\nSnapshot (all zones): {save_snapshot(resp, args.label)}")


def cmd_diff(args) -> None:
    a_path, b_path = latest_snapshot(args.a), latest_snapshot(args.b)
    a = flatten(json.loads(a_path.read_text()))
    b = flatten(json.loads(b_path.read_text()))
    print(f"A: {a_path.name}\nB: {b_path.name}\n")
    changed = 0
    for key in sorted(set(a) | set(b)):
        if args.zone and not key.lower().startswith(args.zone.lower()):
            continue
        if a.get(key) != b.get(key):
            field = key.rsplit(".", 1)[-1]
            print(f"  {key}\n      {fmt_value(field, a.get(key))}\n   -> {fmt_value(field, b.get(key))}")
            changed += 1
    print(f"\n{changed} field(s) changed")


def push_mode(args, mode: str, manual_c: float | None) -> None:
    token, sid = session()
    zone = find_zone(read_smarthome(token, sid), args.zone)
    devices = devices_of(zone)
    if not devices:
        sys.exit(f"Zone {zone.get('zone_label')} has no devices")

    payloads = []
    for dev in devices:
        query = {
            "token": token,
            "smarthome_id": sid,
            "context": "1",
            "query[id_device]": dev["id_device"],
            "query[gv_mode]": mode,
            "query[nv_mode]": mode,
        }
        if manual_c is not None:
            query["query[consigne_manuel]"] = c_to_api(manual_c)
        payloads.append(query)

    print(f"Zone: {zone.get('zone_label')}  mode -> {mode} ({KNOWN_MODES.get(mode, 'UNKNOWN')})"
          + (f", consigne_manuel -> {manual_c}°C ({c_to_api(manual_c)})" if manual_c is not None else ""))
    for p in payloads:
        shown = {k: ("<token>" if k == "token" else v) for k, v in p.items()}
        print("  POST /query/push/ " + json.dumps(shown))

    if not args.yes:
        print("\nDry run: nothing sent. Add --yes to send.")
        return

    for p in payloads:
        resp = post(f"{API_BASE}/query/push/", p, token)
        print("  response: " + json.dumps(resp)[:500])

    print(f"\nWaiting {args.wait}s for the thermostat to pick it up...")
    time.sleep(args.wait)
    resp = read_smarthome(token, sid)
    print_zone(find_zone(resp, args.zone))
    label = args.label or (f"after-mode{mode}" + (f"-{manual_c}c" if manual_c is not None else ""))
    print(f"\nSnapshot (all zones): {save_snapshot(resp, label)}")


def cmd_set_mode(args) -> None:
    push_mode(args, str(args.mode), args.manual_c)


def cmd_restore(args) -> None:
    push_mode(args, "8", None)


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    sub = p.add_subparsers(dest="cmd", required=True)

    d = sub.add_parser("dump", help="read-only: print a zone's raw fields and save a snapshot")
    d.add_argument("--zone", default=DEFAULT_ZONE)
    d.add_argument("--all", action="store_true", help="print every zone")
    d.add_argument("--label", default="dump")
    d.set_defaults(func=cmd_dump)

    df = sub.add_parser("diff", help="read-only: compare the latest snapshots with two labels")
    df.add_argument("a")
    df.add_argument("b")
    df.add_argument("--zone", help="only show fields for zones starting with this name")
    df.set_defaults(func=cmd_diff)

    for name, func, help_text in (
        ("set-mode", cmd_set_mode, "WRITE: push a mode (and optional manual temp)"),
        ("restore", cmd_restore, "WRITE: push mode 8 (Auto) to return to the schedule"),
    ):
        s = sub.add_parser(name, help=help_text)
        s.add_argument("--zone", default=DEFAULT_ZONE)
        if name == "set-mode":
            s.add_argument("--mode", required=True, type=int)
            s.add_argument("--manual-c", type=float, help="also set consigne_manuel, in °C")
        s.add_argument("--label")
        s.add_argument("--wait", type=int, default=5)
        s.add_argument("--yes", action="store_true", help="actually send the request")
        s.set_defaults(func=func)

    args = p.parse_args()
    args.func(args)


if __name__ == "__main__":
    main()
