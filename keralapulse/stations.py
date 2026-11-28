"""Curated monitoring stations across Kerala districts and major Indian hubs."""

from __future__ import annotations

from dataclasses import asdict, dataclass


@dataclass(frozen=True, slots=True)
class Station:
    code: str
    name: str
    state: str
    zone: str  # "kerala" or "india"
    latitude: float
    longitude: float
    aliases: tuple[str, ...] = ()

    def to_dict(self) -> dict[str, object]:
        return asdict(self)


STATIONS: tuple[Station, ...] = (
    Station("CLT", "Kozhikode", "Kerala", "kerala", 11.2588, 75.7804, ("calicut", "kozhikode")),
    Station("COK", "Kochi", "Kerala", "kerala", 9.9312, 76.2673, ("ernakulam", "cochin", "kochi")),
    Station("TRV", "Thiruvananthapuram", "Kerala", "kerala", 8.5241, 76.9366, ("trivandrum", "tvm")),
    Station("TCR", "Thrissur", "Kerala", "kerala", 10.5276, 76.2144, ("trichur", "thrissur")),
    Station("CNN", "Kannur", "Kerala", "kerala", 11.8745, 75.3704, ("cannanore", "kannur")),
    Station("WYD", "Wayanad (Kalpetta)", "Kerala", "kerala", 11.6103, 76.0828, ("wayanad", "kalpetta")),
    Station("ALP", "Alappuzha", "Kerala", "kerala", 9.4981, 76.3388, ("alleppey", "alappuzha")),
    Station("PKD", "Palakkad", "Kerala", "kerala", 10.7867, 76.6548, ("palghat", "palakkad")),
    Station("BLR", "Bengaluru", "Karnataka", "india", 12.9716, 77.5946, ("bangalore", "bengaluru")),
    Station("MAA", "Chennai", "Tamil Nadu", "india", 13.0827, 80.2707, ("madras", "chennai")),
    Station("BOM", "Mumbai", "Maharashtra", "india", 19.0760, 72.8777, ("bombay", "mumbai")),
    Station("DEL", "New Delhi", "Delhi", "india", 28.6139, 77.2090, ("delhi", "new delhi")),
)

_BY_KEY: dict[str, Station] = {}
for _st in STATIONS:
    _BY_KEY[_st.code.lower()] = _st
    _BY_KEY[_st.name.lower()] = _st
    for _alias in _st.aliases:
        _BY_KEY[_alias.lower()] = _st


def list_stations(zone: str | None = None) -> list[Station]:
    if zone is None or zone == "all":
        return list(STATIONS)
    norm = zone.strip().lower()
    if norm not in {"kerala", "india"}:
        raise ValueError(f"Unknown zone '{zone}'. Expected 'kerala', 'india', or 'all'.")
    return [s for s in STATIONS if s.zone == norm]


def resolve_station(query: str) -> Station:
    key = query.strip().lower()
    if key in _BY_KEY:
        return _BY_KEY[key]
    for st in STATIONS:
        if key in st.name.lower():
            return st
    available = ", ".join(s.code for s in STATIONS)
    raise ValueError(f"Unknown station '{query}'. Try one of: {available}")
