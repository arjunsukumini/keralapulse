import unittest

from keralapulse.alerts import classify_aqi, classify_imd_rain, evaluate_advisories


class AlertTests(unittest.TestCase):
    def test_imd_rain_thresholds(self) -> None:
        self.assertEqual(classify_imd_rain(0.0), ("Dry / Trace", "none"))
        self.assertEqual(classify_imd_rain(15.5), ("Light Rain", "none"))
        self.assertEqual(classify_imd_rain(15.6), ("Moderate Rain", "watch"))
        self.assertEqual(classify_imd_rain(64.5), ("Heavy Rain", "yellow"))
        self.assertEqual(classify_imd_rain(115.6), ("Very Heavy Rain", "orange"))
        self.assertEqual(classify_imd_rain(204.5), ("Extremely Heavy Rain", "red"))

    def test_aqi_bands(self) -> None:
        self.assertEqual(classify_aqi(42), ("Good", "none"))
        self.assertEqual(classify_aqi(88), ("Moderate", "watch"))
        self.assertEqual(classify_aqi(135), ("Sensitive Groups", "yellow"))
        self.assertEqual(classify_aqi(178), ("Unhealthy", "orange"))
        self.assertEqual(classify_aqi(260), ("Very Unhealthy", "red"))

    def test_advisories_sorted_by_severity(self) -> None:
        alerts = evaluate_advisories(
            rain_24h_mm=140.0,
            us_aqi=120.0,
            apparent_temp_c=38.0,
            uv_index=9.2,
            wind_gust_kmh=55.0,
        )
        self.assertEqual(alerts[0].level, "orange")
        self.assertEqual(alerts[0].category, "rain")
        categories = {a.category for a in alerts}
        self.assertEqual(categories, {"rain", "aqi", "heat", "uv", "wind"})
