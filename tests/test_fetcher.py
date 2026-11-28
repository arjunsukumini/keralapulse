import unittest
from datetime import datetime

from keralapulse.fetcher import IST, fetch_readings
from keralapulse.stations import resolve_station


class FetcherTests(unittest.TestCase):
    def test_offline_model_returns_24h_hourly_series(self) -> None:
        clt = resolve_station("CLT")
        readings = fetch_readings([clt], offline=True, now=datetime(2026, 11, 28, 21, 0, tzinfo=IST))
        self.assertEqual(len(readings), 1)
        r = readings[0]
        self.assertEqual(r.station_code, "CLT")
        self.assertEqual(r.source, "offline-model")
        self.assertEqual(len(r.hourly_rain), 24)
        self.assertGreaterEqual(r.rain_24h_mm, 0.0)

    def test_parses_injected_open_meteo_payload(self) -> None:
        clt = resolve_station("CLT")
        del_st = resolve_station("DEL")

        def fake_fetch(url: str):
            if "air-quality" in url:
                return [
                    {"current": {"us_aqi": 38, "european_aqi": 31, "pm2_5": 9.4, "pm10": 16.2, "nitrogen_dioxide": 11.0, "ozone": 42.0}},
                    {"current": {"us_aqi": 182, "european_aqi": 140, "pm2_5": 98.5, "pm10": 164.0, "nitrogen_dioxide": 48.0, "ozone": 56.0}},
                ]
            return [
                {
                    "current": {
                        "time": "2026-11-28T21:00",
                        "temperature_2m": 27.4,
                        "relative_humidity_2m": 82,
                        "apparent_temperature": 31.1,
                        "rain": 1.2,
                        "weather_code": 61,
                        "wind_speed_10m": 11.0,
                        "wind_gusts_10m": 22.0,
                    },
                    "hourly": {
                        "time": ["2026-11-28T20:00", "2026-11-28T21:00", "2026-11-28T22:00"],
                        "precipitation": [0.0, 2.5, 4.0],
                        "precipitation_probability": [20, 70, 80],
                        "uv_index": [0.0, 0.0, 0.0],
                    },
                },
                {
                    "current": {
                        "time": "2026-11-28T21:00",
                        "temperature_2m": 19.2,
                        "relative_humidity_2m": 54,
                        "apparent_temperature": 18.8,
                        "rain": 0.0,
                        "weather_code": 2,
                        "wind_speed_10m": 6.0,
                        "wind_gusts_10m": 12.0,
                    },
                    "hourly": {
                        "time": ["2026-11-28T21:00", "2026-11-28T22:00"],
                        "precipitation": [0.0, 0.0],
                        "precipitation_probability": [5, 5],
                        "uv_index": [0.0, 0.0],
                    },
                },
            ]

        readings = fetch_readings([clt, del_st], fetch_fn=fake_fetch)
        self.assertEqual(len(readings), 2)
        self.assertEqual(readings[0].rain_24h_mm, 6.5)
        self.assertEqual(readings[0].aqi_band, "Good")
        self.assertEqual(readings[1].aqi_band, "Unhealthy")
        self.assertEqual(readings[1].alerts[0].category, "aqi")
