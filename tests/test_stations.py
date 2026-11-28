import unittest

from keralapulse.stations import list_stations, resolve_station


class StationTests(unittest.TestCase):
    def test_zone_filtering_counts(self) -> None:
        self.assertEqual(len(list_stations("all")), 12)
        self.assertEqual(len(list_stations("kerala")), 8)
        self.assertEqual(len(list_stations("india")), 4)

    def test_aliases_resolve_cleanly(self) -> None:
        self.assertEqual(resolve_station("calicut").code, "CLT")
        self.assertEqual(resolve_station("tvm").code, "TRV")
        self.assertEqual(resolve_station("Cochin").code, "COK")
        self.assertEqual(resolve_station("wayanad").code, "WYD")

    def test_unknown_station_raises(self) -> None:
        with self.assertRaises(ValueError):
            resolve_station("atlantis")
