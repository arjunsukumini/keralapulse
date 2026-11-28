# KeralaPulse

[![Tests](https://github.com/arjunsukumini/keralapulse/actions/workflows/tests.yml/badge.svg)](https://github.com/arjunsukumini/keralapulse/actions/workflows/tests.yml)
![Python 3.11+](https://img.shields.io/badge/python-3.11%2B-blue)
[![License: All Rights Reserved](https://img.shields.io/badge/License-All%20Rights%20Reserved-lightgrey.svg)](LICENSE)

**Local-first rainfall, IMD severity alert, and air-quality (AQI) tracker for Kerala and major Indian cities.**

KeralaPulse polls live weather and air-quality telemetry from [Open-Meteo](https://open-meteo.com/) (no API key required), classifies 24-hour rainfall using **India Meteorological Department (IMD)** thresholds, stores timestamped snapshots locally in SQLite, and exports a static web dashboard you can host directly on GitHub Pages.

---

## Features

- **12 Indian Monitoring Stations:** Covers 8 Kerala districts (`CLT` Kozhikode, `COK` Kochi, `TRV` Thiruvananthapuram, `TCR` Thrissur, `CNN` Kannur, `WYD` Wayanad, `ALP` Alappuzha, `PKD` Palakkad) plus 4 major hubs (`BLR`, `MAA`, `BOM`, `DEL`).
- **IMD Rainfall & AQI Advisories:** Classifies 24-hour accumulated rain against IMD bands (`15.6–64.4 mm` Moderate, `64.5–115.5 mm` Heavy / Yellow, `115.6–204.4 mm` Very Heavy / Orange, `≥204.5 mm` Extremely Heavy / Red) alongside US AQI, PM2.5, PM10, NO₂, Ozone, heat stress, and peak UV.
- **Local-First SQLite History:** Every `snapshot` run stores station readings and triggered advisories in a local SQLite database so you can track trends offline.
- **Zero-Dependency Stack:** Built purely with Python 3.11+ standard library and vanilla HTML/CSS/ES modules.
- **Live + Static Dashboard:** `docs/` renders immediately from a committed snapshot (`docs/data/latest.json`, refreshed on schedule by GitHub Actions) and supports one-click live browser refreshes from Open-Meteo.

---

## Quick Start

```bash
git clone https://github.com/arjunsukumini/keralapulse.git
cd keralapulse

# List monitored stations
python -m keralapulse stations

# Check one station live (or add --offline for deterministic offline output)
python -m keralapulse check kozhikode

# Poll all Kerala stations, save to local SQLite, and export static JSON
python -m keralapulse snapshot --zone kerala --export docs/data/latest.json

# Inspect stored local history and recent advisories
python -m keralapulse history CLT
python -m keralapulse alerts --hours 48

# Launch the local dashboard + SQLite history API
python -m keralapulse serve --port 8787
```

Optional editable install:

```bash
pip install -e .
keralapulse check kochi --save
```

---

## Project Layout

```text
keralapulse/
├── keralapulse/
│   ├── stations.py     # Kerala district & Indian metro coordinates + aliases
│   ├── alerts.py       # IMD rainfall bands, AQI categories, heat/UV advisories
│   ├── fetcher.py      # Open-Meteo weather + air-quality client & offline model
│   ├── store.py        # SQLite snapshot/alert store + static JSON exporter
│   ├── server.py       # Local HTTP server for dashboard and /api/history
│   └── cli.py          # Command-line interface
├── docs/               # Static GitHub Pages dashboard (index.html, app.js, styles.css)
└── tests/              # Unit and integration tests
```

## Running Tests

```bash
python -m unittest discover -s tests -v
```

## License

All Rights Reserved — see [LICENSE](LICENSE). Built for viewing and personal use; copying, redistribution, or re-publishing as your own is not permitted.

Built by [Arjun S M](https://arjunsukumini.github.io/) ([@arjunsukumini](https://github.com/arjunsukumini)).
