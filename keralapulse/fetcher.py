"""Weather and air-quality telemetry client backed by Open-Meteo."""

from __future__ import annotations

import json
import math
import urllib.parse
import urllib.request
from dataclasses import asdict, dataclass
from datetime import datetime, timedelta, timezone
from typing import Any, Callable, Sequence

from .alerts import AlertItem, classify_aqi, classify_imd_rain, evaluate_advisories
from .stations import Station

IST = timezone(timedelta(hours=5, minutes=30))

WEATHER_URL = "https://api.open-meteo.com/v1/forecast"
AIR_QUALITY_URL = "https://air-quality-api.open-meteo.com/v1/air-quality"

FetchFn = Callable[[str], Any]


@dataclass(frozen=True, slots=True)
class HourlyRainPoint:
    time_iso: str
    rain_mm: float
    precip_prob: int

    def to_dict(self) -> dict[str, object]:
        return asdict(self)


@dataclass(frozen=True, slots=True)
class StationReading:
    station_code: str
    station_name: str
    state: str
    zone: str
    latitude: float
    longitude: float
    observed_at: str
    source: str
    temp_c: float
    apparent_temp_c: float
    humidity_pct: int
    wind_kmh: float
    wind_gust_kmh: float
    rain_now_mm: float
    rain_24h_mm: float
    uv_index: float
    weather_code: int
    us_aqi: float
    eu_aqi: float
    pm2_5: float
    pm10: float
    no2: float
    ozone: float
    rain_band: str
    rain_level: str
    aqi_band: str
    aqi_level: str
    alerts: tuple[AlertItem, ...]
    hourly_rain: tuple[HourlyRainPoint, ...]

    def to_dict(self) -> dict[str, object]:
        data = asdict(self)
        data["alerts"] = [a.to_dict() for a in self.alerts]
        data["hourly_rain"] = [p.to_dict() for p in self.hourly_rain]
        return data


def default_fetch_json(url: str, timeout: float = 12.0) -> Any:
    req = urllib.request.Request(
        url,
        headers={"User-Agent": "keralapulse/0.1 (+https://github.com/arjunsukumini/keralapulse)"},
    )
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return json.loads(resp.read().decode("utf-8"))


def _build_weather_url(stations: Sequence[Station]) -> str:
    params = urllib.parse.urlencode(
        {
            "latitude": ",".join(f"{s.latitude:.4f}" for s in stations),
            "longitude": ",".join(f"{s.longitude:.4f}" for s in stations),
            "current": ",".join(
                [
                    "temperature_2m",
                    "relative_humidity_2m",
                    "apparent_temperature",
                    "rain",
                    "weather_code",
                    "wind_speed_10m",
                    "wind_gusts_10m",
                ]
            ),
            "hourly": "precipitation,precipitation_probability,uv_index",
            "forecast_days": "2",
            "timezone": "Asia/Kolkata",
        }
    )
    return f"{WEATHER_URL}?{params}"


def _build_aqi_url(stations: Sequence[Station]) -> str:
    params = urllib.parse.urlencode(
        {
            "latitude": ",".join(f"{s.latitude:.4f}" for s in stations),
            "longitude": ",".join(f"{s.longitude:.4f}" for s in stations),
            "current": ",".join(
                [
                    "us_aqi",
                    "european_aqi",
                    "pm10",
                    "pm2_5",
                    "nitrogen_dioxide",
                    "ozone",
                ]
            ),
            "timezone": "Asia/Kolkata",
        }
    )
    return f"{AIR_QUALITY_URL}?{params}"


def _normalize_batch(payload: Any, expected_count: int) -> list[dict[str, Any]]:
    if isinstance(payload, list):
        if len(payload) != expected_count:
            raise ValueError(f"Expected {expected_count} station payloads, got {len(payload)}")
        return payload
    if isinstance(payload, dict):
        if expected_count != 1:
            raise ValueError(f"Expected list of {expected_count} payloads, got single object")
        return [payload]
    raise TypeError(f"Unexpected JSON payload type: {type(payload).__name__}")


def _next_24h_slice(weather_item: dict[str, Any], current_time: str) -> tuple[list[HourlyRainPoint], float]:
    hourly = weather_item.get("hourly") or {}
    times: list[str] = list(hourly.get("time") or [])
    precips: list[float] = list(hourly.get("precipitation") or [])
    probs: list[int] = list(hourly.get("precipitation_probability") or [])
    uvs: list[float] = list(hourly.get("uv_index") or [])

    # Align hourly forecast to the current observation hour (trimmed to hour prefix).
    hour_prefix = current_time[:13]
    start_idx = 0
    for idx, ts in enumerate(times):
        if ts.startswith(hour_prefix) or ts >= current_time:
            start_idx = idx
            break

    points: list[HourlyRainPoint] = []
    peak_uv = 0.0
    end_idx = min(len(times), start_idx + 24)
    for idx in range(start_idx, end_idx):
        rain_val = float(precips[idx] or 0.0) if idx < len(precips) else 0.0
        prob_val = int(probs[idx] or 0) if idx < len(probs) else 0
        uv_val = float(uvs[idx] or 0.0) if idx < len(uvs) else 0.0
        peak_uv = max(peak_uv, uv_val)
        points.append(
            HourlyRainPoint(
                time_iso=times[idx],
                rain_mm=round(rain_val, 2),
                precip_prob=prob_val,
            )
        )
    return points, round(peak_uv, 1)


def _offline_reading(station: Station, now: datetime) -> StationReading:
    """Deterministic fallback reading for offline testing and demos."""
    seed = sum(ord(ch) for ch in station.code)
    coastal_bias = 1.0 if station.zone == "kerala" else 0.45
    temp = round(26.5 + (seed % 7) * 0.9 + (3.2 if station.code in {"DEL", "PKD"} else 0.0), 1)
    humidity = min(94, int(62 + (seed % 18) + (14 if station.zone == "kerala" else -10)))
    apparent = round(temp + (humidity - 60) * 0.09, 1)
    rain_now = round((seed % 5) * 0.4 * coastal_bias, 1)

    hourly: list[HourlyRainPoint] = []
    base_hour = now.replace(minute=0, second=0, microsecond=0)
    for offset in range(24):
        slot = base_hour + timedelta(hours=offset)
        wave = max(0.0, math.sin((offset + (seed % 6)) / 3.8))
        rain_mm = round(wave * (3.1 if station.zone == "kerala" else 0.9), 2)
        prob = min(95, int(15 + wave * (70 if station.zone == "kerala" else 35)))
        hourly.append(HourlyRainPoint(time_iso=slot.strftime("%Y-%m-%dT%H:%M"), rain_mm=rain_mm, precip_prob=prob))

    rain_24h = round(sum(p.rain_mm for p in hourly), 1)
    us_aqi = float(28 + (seed % 40) + (115 if station.code == "DEL" else 42 if station.code == "BOM" else 0))
    eu_aqi = round(us_aqi * 0.82, 1)
    pm2_5 = round(us_aqi * 0.42, 1)
    pm10 = round(pm2_5 * 1.65, 1)
    no2 = round(10.0 + (seed % 18) + (14.0 if station.zone == "india" else 0.0), 1)
    ozone = round(34.0 + (seed % 25), 1)
    uv = round(7.2 if station.zone == "kerala" else 8.4, 1)
    wind = round(8.5 + (seed % 9), 1)
    gust = round(wind * 1.8, 1)

    rain_band, rain_level = classify_imd_rain(rain_24h)
    aqi_band, aqi_level = classify_aqi(us_aqi)
    alerts = tuple(
        evaluate_advisories(
            rain_24h_mm=rain_24h,
            us_aqi=us_aqi,
            apparent_temp_c=apparent,
            uv_index=uv,
            wind_gust_kmh=gust,
        )
    )
    return StationReading(
        station_code=station.code,
        station_name=station.name,
        state=station.state,
        zone=station.zone,
        latitude=station.latitude,
        longitude=station.longitude,
        observed_at=now.isoformat(timespec="minutes"),
        source="offline-model",
        temp_c=temp,
        apparent_temp_c=apparent,
        humidity_pct=humidity,
        wind_kmh=wind,
        wind_gust_kmh=gust,
        rain_now_mm=rain_now,
        rain_24h_mm=rain_24h,
        uv_index=uv,
        weather_code=61 if rain_now > 0.2 else 2,
        us_aqi=us_aqi,
        eu_aqi=eu_aqi,
        pm2_5=pm2_5,
        pm10=pm10,
        no2=no2,
        ozone=ozone,
        rain_band=rain_band,
        rain_level=rain_level,
        aqi_band=aqi_band,
        aqi_level=aqi_level,
        alerts=alerts,
        hourly_rain=tuple(hourly),
    )


def fetch_readings(
    stations: Sequence[Station],
    *,
    offline: bool = False,
    fetch_fn: FetchFn | None = None,
    now: datetime | None = None,
) -> list[StationReading]:
    """Fetch weather and air-quality readings for one or more stations."""
    if not stations:
        return []

    ref_now = (now or datetime.now(IST)).astimezone(IST)
    if offline:
        return [_offline_reading(st, ref_now) for st in stations]

    getter = fetch_fn or default_fetch_json
    weather_raw = _normalize_batch(getter(_build_weather_url(stations)), len(stations))
    aqi_raw = _normalize_batch(getter(_build_aqi_url(stations)), len(stations))

    readings: list[StationReading] = []
    for station, w_item, a_item in zip(stations, weather_raw, aqi_raw):
        w_cur = w_item.get("current") or {}
        a_cur = a_item.get("current") or {}
        observed_raw = str(w_cur.get("time") or ref_now.strftime("%Y-%m-%dT%H:%M"))
        observed_at = observed_raw if "+" in observed_raw or observed_raw.endswith("Z") else f"{observed_raw}+05:30"

        hourly_rain, peak_uv = _next_24h_slice(w_item, observed_raw)
        rain_24h = round(sum(p.rain_mm for p in hourly_rain), 1)

        temp_c = float(w_cur.get("temperature_2m") or 0.0)
        apparent_c = float(w_cur.get("apparent_temperature") or temp_c)
        humidity = int(round(float(w_cur.get("relative_humidity_2m") or 0)))
        wind_kmh = float(w_cur.get("wind_speed_10m") or 0.0)
        wind_gust = float(w_cur.get("wind_gusts_10m") or wind_kmh)
        rain_now = float(w_cur.get("rain") or 0.0)
        weather_code = int(w_cur.get("weather_code") or 0)

        us_aqi = float(a_cur.get("us_aqi") or 0.0)
        eu_aqi = float(a_cur.get("european_aqi") or 0.0)
        pm2_5 = float(a_cur.get("pm2_5") or 0.0)
        pm10 = float(a_cur.get("pm10") or 0.0)
        no2 = float(a_cur.get("nitrogen_dioxide") or 0.0)
        ozone = float(a_cur.get("ozone") or 0.0)

        rain_band, rain_level = classify_imd_rain(rain_24h)
        aqi_band, aqi_level = classify_aqi(us_aqi)
        alerts = tuple(
            evaluate_advisories(
                rain_24h_mm=rain_24h,
                us_aqi=us_aqi,
                apparent_temp_c=apparent_c,
                uv_index=peak_uv,
                wind_gust_kmh=wind_gust,
            )
        )

        readings.append(
            StationReading(
                station_code=station.code,
                station_name=station.name,
                state=station.state,
                zone=station.zone,
                latitude=station.latitude,
                longitude=station.longitude,
                observed_at=observed_at,
                source="open-meteo",
                temp_c=round(temp_c, 1),
                apparent_temp_c=round(apparent_c, 1),
                humidity_pct=humidity,
                wind_kmh=round(wind_kmh, 1),
                wind_gust_kmh=round(wind_gust, 1),
                rain_now_mm=round(rain_now, 1),
                rain_24h_mm=rain_24h,
                uv_index=peak_uv,
                weather_code=weather_code,
                us_aqi=round(us_aqi, 1),
                eu_aqi=round(eu_aqi, 1),
                pm2_5=round(pm2_5, 1),
                pm10=round(pm10, 1),
                no2=round(no2, 1),
                ozone=round(ozone, 1),
                rain_band=rain_band,
                rain_level=rain_level,
                aqi_band=aqi_band,
                aqi_level=aqi_level,
                alerts=alerts,
                hourly_rain=tuple(hourly_rain),
            )
        )

    return readings
