"""India-specific rainfall, AQI, and heat advisory classification."""

from __future__ import annotations

from dataclasses import asdict, dataclass


@dataclass(frozen=True, slots=True)
class AlertItem:
    category: str   # "rain", "aqi", "heat", "uv"
    level: str      # "watch", "yellow", "orange", "red"
    title: str
    detail: str

    def to_dict(self) -> dict[str, str]:
        return asdict(self)


def classify_imd_rain(rain_24h_mm: float) -> tuple[str, str]:
    """Classify 24-hour accumulated rainfall using IMD severity bands.

    Returns (label, alert_level) where alert_level is one of:
    none, watch, yellow, orange, red.
    """
    mm = max(0.0, float(rain_24h_mm))
    if mm < 2.5:
        return ("Dry / Trace", "none")
    if mm < 15.6:
        return ("Light Rain", "none")
    if mm < 64.5:
        return ("Moderate Rain", "watch")
    if mm < 115.6:
        return ("Heavy Rain", "yellow")
    if mm < 204.5:
        return ("Very Heavy Rain", "orange")
    return ("Extremely Heavy Rain", "red")


def classify_aqi(us_aqi: float) -> tuple[str, str]:
    """Map US AQI scale into readable health band and severity level."""
    aqi = max(0.0, float(us_aqi))
    if aqi <= 50:
        return ("Good", "none")
    if aqi <= 100:
        return ("Moderate", "watch")
    if aqi <= 150:
        return ("Sensitive Groups", "yellow")
    if aqi <= 200:
        return ("Unhealthy", "orange")
    if aqi <= 300:
        return ("Very Unhealthy", "red")
    return ("Hazardous", "red")


def evaluate_advisories(
    *,
    rain_24h_mm: float,
    us_aqi: float,
    apparent_temp_c: float,
    uv_index: float,
    wind_gust_kmh: float = 0.0,
) -> list[AlertItem]:
    """Return active advisories ordered from highest severity down."""
    alerts: list[AlertItem] = []

    rain_label, rain_level = classify_imd_rain(rain_24h_mm)
    if rain_level in {"yellow", "orange", "red"}:
        alerts.append(
            AlertItem(
                category="rain",
                level=rain_level,
                title=f"IMD {rain_label}",
                detail=f"{rain_24h_mm:.1f} mm expected over the next 24h.",
            )
        )

    aqi_label, aqi_level = classify_aqi(us_aqi)
    if aqi_level in {"yellow", "orange", "red"}:
        alerts.append(
            AlertItem(
                category="aqi",
                level=aqi_level,
                title=f"Air Quality: {aqi_label}",
                detail=f"US AQI {us_aqi:.0f}; reduce prolonged outdoor exertion.",
            )
        )

    if apparent_temp_c >= 41.0:
        alerts.append(
            AlertItem(
                category="heat",
                level="orange",
                title="High Heat Stress",
                detail=f"Feels like {apparent_temp_c:.1f} C.",
            )
        )
    elif apparent_temp_c >= 37.5:
        alerts.append(
            AlertItem(
                category="heat",
                level="yellow",
                title="Warm Heat Advisory",
                detail=f"Feels like {apparent_temp_c:.1f} C.",
            )
        )

    if uv_index >= 8.0:
        alerts.append(
            AlertItem(
                category="uv",
                level="yellow",
                title="Very High UV",
                detail=f"UV index {uv_index:.1f}; midday shade advised.",
            )
        )

    if wind_gust_kmh >= 50.0:
        alerts.append(
            AlertItem(
                category="wind",
                level="yellow",
                title="Strong Gusts",
                detail=f"Gusts reaching {wind_gust_kmh:.0f} km/h.",
            )
        )

    rank = {"red": 0, "orange": 1, "yellow": 2, "watch": 3}
    alerts.sort(key=lambda item: rank.get(item.level, 9))
    return alerts
