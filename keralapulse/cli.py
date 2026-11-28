"""Command-line entrypoint for KeralaPulse."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Sequence

from . import __version__
from .fetcher import fetch_readings
from .server import serve_dashboard
from .stations import list_stations, resolve_station
from .store import PulseStore, export_snapshot_json


def _cmd_stations(args: argparse.Namespace) -> int:
    stations = list_stations(args.zone)
    if args.json:
        print(json.dumps([s.to_dict() for s in stations], indent=2))
        return 0

    print(f"{'CODE':<6} {'STATION':<22} {'STATE':<14} {'ZONE':<8} {'COORDS'}")
    print("-" * 68)
    for st in stations:
        print(
            f"{st.code:<6} {st.name:<22} {st.state:<14} {st.zone:<8} "
            f"{st.latitude:.2f}, {st.longitude:.2f}"
        )
    return 0


def _cmd_check(args: argparse.Namespace) -> int:
    station = resolve_station(args.station)
    reading = fetch_readings([station], offline=args.offline)[0]
    if args.save:
        PulseStore(args.db).save_readings([reading])

    if args.json:
        print(json.dumps(reading.to_dict(), indent=2))
        return 0

    print(f"KeralaPulse | {reading.station_name} ({reading.station_code}, {reading.state}) [{reading.source}]")
    print(f"Observed    : {reading.observed_at}")
    print(
        f"Temperature : {reading.temp_c:.1f} C (feels like {reading.apparent_temp_c:.1f} C) | "
        f"Humidity: {reading.humidity_pct}%"
    )
    print(
        f"Rainfall    : {reading.rain_now_mm:.1f} mm now | {reading.rain_24h_mm:.1f} mm / 24h "
        f"({reading.rain_band})"
    )
    print(
        f"Air Quality : US AQI {reading.us_aqi:.0f} ({reading.aqi_band}) | "
        f"PM2.5 {reading.pm2_5:.1f} ug/m3 | PM10 {reading.pm10:.1f} ug/m3"
    )
    print(
        f"Wind & UV   : {reading.wind_kmh:.1f} km/h (gusts {reading.wind_gust_kmh:.1f}) | "
        f"Peak UV {reading.uv_index:.1f}"
    )

    if reading.alerts:
        print("\nActive Advisories:")
        for alert in reading.alerts:
            print(f"  [{alert.level.upper()}] {alert.title} — {alert.detail}")
    else:
        print("\nActive Advisories: None")
    return 0


def _cmd_snapshot(args: argparse.Namespace) -> int:
    stations = list_stations(args.zone)
    readings = fetch_readings(stations, offline=args.offline)
    store = PulseStore(args.db)
    saved = store.save_readings(readings)

    exported_path: Path | None = None
    if args.export:
        exported_path = export_snapshot_json(readings, args.export)

    if args.json:
        payload = {
            "saved_count": saved,
            "db_path": str(store.db_path),
            "exported_to": str(exported_path) if exported_path else None,
            "stations": [r.to_dict() for r in readings],
        }
        print(json.dumps(payload, indent=2))
        return 0

    print(f"Saved {saved} station snapshots -> {store.db_path}")
    if exported_path:
        print(f"Exported static dashboard JSON -> {exported_path}")
    print()
    print(f"{'CODE':<5} {'STATION':<20} {'TEMP':>6} {'RAIN 24H':>10} {'AQI':>6} {'STATUS'}")
    print("-" * 74)
    for r in readings:
        flag = r.alerts[0].title if r.alerts else "Normal"
        print(
            f"{r.station_code:<5} {r.station_name:<20} {r.temp_c:>5.1f}C "
            f"{r.rain_24h_mm:>8.1f}mm {r.us_aqi:>6.0f} {flag}"
        )
    return 0


def _cmd_history(args: argparse.Namespace) -> int:
    station = resolve_station(args.station)
    store = PulseStore(args.db)
    rows = store.get_history(station.code, limit=args.limit)

    if args.json:
        print(json.dumps({"station": station.to_dict(), "history": rows}, indent=2))
        return 0

    if not rows:
        print(f"No snapshots stored yet for {station.name} ({station.code}). Run `keralapulse snapshot` first.")
        return 0

    print(f"Local Snapshot History | {station.name} ({station.code})")
    print(f"{'CAPTURED AT':<26} {'TEMP':>6} {'HUM':>5} {'RAIN 24H':>10} {'AQI':>6} {'PM2.5':>7}")
    print("-" * 68)
    for row in rows:
        print(
            f"{row['captured_at']:<26} {row['temp_c']:>5.1f}C {row['humidity_pct']:>4}% "
            f"{row['rain_24h_mm']:>8.1f}mm {row['us_aqi']:>6.0f} {row['pm2_5']:>7.1f}"
        )
    return 0


def _cmd_alerts(args: argparse.Namespace) -> int:
    store = PulseStore(args.db)
    rows = store.get_recent_alerts(hours=args.hours)
    if args.json:
        print(json.dumps(rows, indent=2))
        return 0

    if not rows:
        print(f"No advisories recorded in the last {args.hours} hours.")
        return 0

    print(f"Recent Advisories (last {args.hours}h)")
    print("-" * 72)
    for row in rows:
        print(
            f"[{row['level'].upper():<6}] {row['station_name']} ({row['station_code']}) | "
            f"{row['title']}: {row['detail']} ({row['captured_at']})"
        )
    return 0


def _cmd_serve(args: argparse.Namespace) -> int:
    serve_dashboard(host=args.host, port=args.port, db_path=args.db, offline=args.offline)
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="keralapulse",
        description="Local-first rainfall, weather, and AQI tracker for Kerala and India.",
    )
    parser.add_argument("--version", action="version", version=f"keralapulse {__version__}")
    parser.add_argument("--db", help="Override SQLite database path.")

    sub = parser.add_subparsers(dest="command", required=True)

    p_st = sub.add_parser("stations", help="List built-in monitoring stations.")
    p_st.add_argument("--zone", default="all", choices=["all", "kerala", "india"])
    p_st.add_argument("--json", action="store_true")
    p_st.set_defaults(func=_cmd_stations)

    p_chk = sub.add_parser("check", help="Check live weather, rainfall, and AQI for one station.")
    p_chk.add_argument("station", help="Station code or city name (e.g. CLT, Kozhikode, Kochi, DEL).")
    p_chk.add_argument("--offline", action="store_true", help="Use offline deterministic model.")
    p_chk.add_argument("--save", action="store_true", help="Store reading in local SQLite database.")
    p_chk.add_argument("--json", action="store_true")
    p_chk.set_defaults(func=_cmd_check)

    p_snap = sub.add_parser("snapshot", help="Poll stations and persist a snapshot to SQLite.")
    p_snap.add_argument("--zone", default="all", choices=["all", "kerala", "india"])
    p_snap.add_argument("--offline", action="store_true", help="Use offline deterministic model.")
    p_snap.add_argument("--export", help="Also write static JSON snapshot (e.g. docs/data/latest.json).")
    p_snap.add_argument("--json", action="store_true")
    p_snap.set_defaults(func=_cmd_snapshot)

    p_hist = sub.add_parser("history", help="Show local SQLite snapshot history for a station.")
    p_hist.add_argument("station", help="Station code or city name.")
    p_hist.add_argument("--limit", type=int, default=12)
    p_hist.add_argument("--json", action="store_true")
    p_hist.set_defaults(func=_cmd_history)

    p_al = sub.add_parser("alerts", help="List recent weather and AQI advisories from SQLite.")
    p_al.add_argument("--hours", type=int, default=24)
    p_al.add_argument("--json", action="store_true")
    p_al.set_defaults(func=_cmd_alerts)

    p_srv = sub.add_parser("serve", help="Start local web dashboard with SQLite history API.")
    p_srv.add_argument("--host", default="127.0.0.1")
    p_srv.add_argument("--port", type=int, default=8787)
    p_srv.add_argument("--offline", action="store_true")
    p_srv.set_defaults(func=_cmd_serve)

    return parser


def main(argv: Sequence[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    try:
        return int(args.func(args))
    except ValueError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 2
    except Exception as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1
