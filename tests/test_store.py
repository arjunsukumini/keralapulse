import json
import tempfile
import unittest
from datetime import datetime, timedelta
from pathlib import Path

from keralapulse.fetcher import IST, fetch_readings
from keralapulse.stations import list_stations, resolve_station
from keralapulse.store import PulseStore, export_snapshot_json


class StoreTests(unittest.TestCase):
    def test_persists_snapshots_history_and_alerts(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            db_path = Path(tmp) / "pulse.db"
            store = PulseStore(db_path)

            stations = [resolve_station("CLT"), resolve_station("DEL")]
            t1 = datetime(2026, 11, 28, 18, 0, tzinfo=IST)
            t2 = t1 + timedelta(hours=2)

            r1 = fetch_readings(stations, offline=True, now=t1)
            r2 = fetch_readings(stations, offline=True, now=t2)
            store.save_readings(r1, captured_at=t1)
            store.save_readings(r2, captured_at=t2)

            history = store.get_history("CLT", limit=5)
            self.assertEqual(len(history), 2)
            self.assertGreater(history[0]["captured_at"], history[1]["captured_at"])

            latest = store.get_latest_all()
            self.assertEqual({item["station_code"] for item in latest}, {"CLT", "DEL"})

            recent_alerts = store.get_recent_alerts(hours=24 * 365)
            self.assertTrue(any(a["station_code"] == "DEL" for a in recent_alerts))

    def test_export_snapshot_json(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            out_path = Path(tmp) / "data" / "latest.json"
            readings = fetch_readings(list_stations("kerala"), offline=True)
            export_snapshot_json(readings, out_path)

            payload = json.loads(out_path.read_text(encoding="utf-8"))
            self.assertEqual(payload["station_count"], 8)
            self.assertEqual(len(payload["stations"]), 8)
