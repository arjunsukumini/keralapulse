"""Local-first SQLite snapshot storage and static JSON exporter."""

from __future__ import annotations

import json
import os
import sqlite3
from contextlib import contextmanager
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Iterator

from .fetcher import IST, StationReading


def default_db_path() -> Path:
    env_override = os.environ.get("KERALAPULSE_DB")
    if env_override:
        return Path(env_override).expanduser()
    if os.name == "nt":
        base = Path(os.environ.get("LOCALAPPDATA") or (Path.home() / "AppData" / "Local"))
        return base / "keralapulse" / "pulse.db"
    xdg_data = Path(os.environ.get("XDG_DATA_HOME") or (Path.home() / ".local" / "share"))
    return xdg_data / "keralapulse" / "pulse.db"


SCHEMA_SQL = """
CREATE TABLE IF NOT EXISTS snapshots (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    captured_at TEXT NOT NULL,
    observed_at TEXT NOT NULL,
    station_code TEXT NOT NULL,
    station_name TEXT NOT NULL,
    state TEXT NOT NULL,
    zone TEXT NOT NULL,
    source TEXT NOT NULL,
    temp_c REAL NOT NULL,
    apparent_temp_c REAL NOT NULL,
    humidity_pct INTEGER NOT NULL,
    wind_kmh REAL NOT NULL,
    wind_gust_kmh REAL NOT NULL,
    rain_now_mm REAL NOT NULL,
    rain_24h_mm REAL NOT NULL,
    uv_index REAL NOT NULL,
    us_aqi REAL NOT NULL,
    pm2_5 REAL NOT NULL,
    pm10 REAL NOT NULL,
    rain_band TEXT NOT NULL,
    rain_level TEXT NOT NULL,
    aqi_band TEXT NOT NULL,
    aqi_level TEXT NOT NULL,
    payload_json TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_snapshots_station_time
    ON snapshots (station_code, captured_at DESC);

CREATE TABLE IF NOT EXISTS alerts (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    captured_at TEXT NOT NULL,
    station_code TEXT NOT NULL,
    station_name TEXT NOT NULL,
    category TEXT NOT NULL,
    level TEXT NOT NULL,
    title TEXT NOT NULL,
    detail TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_alerts_time
    ON alerts (captured_at DESC);
"""


class PulseStore:
    def __init__(self, db_path: Path | str | None = None) -> None:
        self.db_path = Path(db_path) if db_path is not None else default_db_path()
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._init_schema()

    @contextmanager
    def _connect(self) -> Iterator[sqlite3.Connection]:
        conn = sqlite3.connect(self.db_path)
        conn.row_factory = sqlite3.Row
        try:
            with conn:
                yield conn
        finally:
            conn.close()

    def _init_schema(self) -> None:
        with self._connect() as conn:
            conn.executescript(SCHEMA_SQL)

    def save_readings(
        self,
        readings: list[StationReading],
        *,
        captured_at: datetime | None = None,
    ) -> int:
        if not readings:
            return 0
        stamp = (captured_at or datetime.now(IST)).astimezone(IST).isoformat(timespec="seconds")
        with self._connect() as conn:
            for item in readings:
                conn.execute(
                    """
                    INSERT INTO snapshots (
                        captured_at, observed_at, station_code, station_name, state, zone,
                        source, temp_c, apparent_temp_c, humidity_pct, wind_kmh, wind_gust_kmh,
                        rain_now_mm, rain_24h_mm, uv_index, us_aqi, pm2_5, pm10,
                        rain_band, rain_level, aqi_band, aqi_level, payload_json
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        stamp,
                        item.observed_at,
                        item.station_code,
                        item.station_name,
                        item.state,
                        item.zone,
                        item.source,
                        item.temp_c,
                        item.apparent_temp_c,
                        item.humidity_pct,
                        item.wind_kmh,
                        item.wind_gust_kmh,
                        item.rain_now_mm,
                        item.rain_24h_mm,
                        item.uv_index,
                        item.us_aqi,
                        item.pm2_5,
                        item.pm10,
                        item.rain_band,
                        item.rain_level,
                        item.aqi_band,
                        item.aqi_level,
                        json.dumps(item.to_dict(), separators=(",", ":")),
                    ),
                )
                for alert in item.alerts:
                    conn.execute(
                        """
                        INSERT INTO alerts (
                            captured_at, station_code, station_name, category, level, title, detail
                        ) VALUES (?, ?, ?, ?, ?, ?, ?)
                        """,
                        (
                            stamp,
                            item.station_code,
                            item.station_name,
                            alert.category,
                            alert.level,
                            alert.title,
                            alert.detail,
                        ),
                    )
        return len(readings)

    def get_history(self, station_code: str, *, limit: int = 12) -> list[dict[str, Any]]:
        code = station_code.strip().upper()
        with self._connect() as conn:
            rows = conn.execute(
                """
                SELECT captured_at, observed_at, station_code, station_name, source,
                       temp_c, apparent_temp_c, humidity_pct, rain_now_mm, rain_24h_mm,
                       us_aqi, pm2_5, pm10, rain_band, aqi_band
                FROM snapshots
                WHERE station_code = ?
                ORDER BY id DESC
                LIMIT ?
                """,
                (code, max(1, limit)),
            ).fetchall()
        return [dict(r) for r in rows]

    def get_latest_all(self) -> list[dict[str, Any]]:
        with self._connect() as conn:
            rows = conn.execute(
                """
                SELECT s.payload_json, s.captured_at
                FROM snapshots s
                INNER JOIN (
                    SELECT station_code, MAX(id) AS max_id
                    FROM snapshots
                    GROUP BY station_code
                ) latest ON s.id = latest.max_id
                ORDER BY s.zone DESC, s.station_name ASC
                """
            ).fetchall()
        results: list[dict[str, Any]] = []
        for row in rows:
            payload = json.loads(row["payload_json"])
            payload["captured_at"] = row["captured_at"]
            results.append(payload)
        return results

    def get_recent_alerts(self, *, hours: int = 24, limit: int = 50) -> list[dict[str, Any]]:
        cutoff = (datetime.now(IST) - timedelta(hours=max(1, hours))).isoformat(timespec="seconds")
        with self._connect() as conn:
            rows = conn.execute(
                """
                SELECT captured_at, station_code, station_name, category, level, title, detail
                FROM alerts
                WHERE captured_at >= ?
                ORDER BY id DESC
                LIMIT ?
                """,
                (cutoff, max(1, limit)),
            ).fetchall()
        return [dict(r) for r in rows]


def build_snapshot_document(readings: list[StationReading]) -> dict[str, Any]:
    generated_at = datetime.now(IST).isoformat(timespec="seconds")
    station_dicts = [r.to_dict() for r in readings]
    active_alerts = [
        {
            "station_code": r.station_code,
            "station_name": r.station_name,
            **a.to_dict(),
        }
        for r in readings
        for a in r.alerts
    ]
    return {
        "generated_at": generated_at,
        "station_count": len(station_dicts),
        "alert_count": len(active_alerts),
        "alerts": active_alerts,
        "stations": station_dicts,
    }


def export_snapshot_json(readings: list[StationReading], output_path: Path | str) -> Path:
    dest = Path(output_path)
    dest.parent.mkdir(parents=True, exist_ok=True)
    document = build_snapshot_document(readings)
    dest.write_text(json.dumps(document, indent=2) + "\n", encoding="utf-8")
    return dest
