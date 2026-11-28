"""Lightweight local HTTP server for the KeralaPulse dashboard and history API."""

from __future__ import annotations

import json
import mimetypes
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

from .fetcher import fetch_readings
from .stations import list_stations, resolve_station
from .store import PulseStore, build_snapshot_document

DEFAULT_DOCS_DIR = Path(__file__).resolve().parent.parent / "docs"


class _PulseHandler(BaseHTTPRequestHandler):
    store: PulseStore
    docs_dir: Path
    offline: bool

    def log_message(self, format: str, *args: object) -> None:  # noqa: A002
        return

    def _send_json(self, status: int, payload: object) -> None:
        body = json.dumps(payload).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def _serve_static(self, rel_path: str) -> None:
        clean = "index.html" if rel_path in {"", "/"} else rel_path.lstrip("/")
        candidate = (self.docs_dir / clean).resolve()
        docs_root = self.docs_dir.resolve()
        if not candidate.is_relative_to(docs_root) or not candidate.is_file():
            self._send_json(HTTPStatus.NOT_FOUND, {"error": "Not found"})
            return
        mime, _ = mimetypes.guess_type(candidate.name)
        data = candidate.read_bytes()
        self.send_response(HTTPStatus.OK)
        self.send_header("Content-Type", f"{mime or 'application/octet-stream'}; charset=utf-8")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self) -> None:  # noqa: N802
        parsed = urlparse(self.path)
        query = parse_qs(parsed.query)

        if parsed.path == "/api/latest":
            try:
                zone = (query.get("zone") or ["all"])[0]
                stations = list_stations(zone)
                readings = fetch_readings(stations, offline=self.offline)
                self.store.save_readings(readings)
                self._send_json(HTTPStatus.OK, build_snapshot_document(readings))
            except Exception as exc:
                self._send_json(HTTPStatus.BAD_GATEWAY, {"error": str(exc)})
            return

        if parsed.path == "/api/history":
            station_q = (query.get("station") or [""])[0]
            limit_raw = (query.get("limit") or ["12"])[0]
            try:
                st = resolve_station(station_q)
                rows = self.store.get_history(st.code, limit=int(limit_raw))
                self._send_json(HTTPStatus.OK, {"station": st.to_dict(), "history": rows})
            except ValueError as exc:
                self._send_json(HTTPStatus.BAD_REQUEST, {"error": str(exc)})
            return

        self._serve_static(parsed.path)


def create_server(
    *,
    host: str = "127.0.0.1",
    port: int = 8787,
    db_path: Path | str | None = None,
    docs_dir: Path | None = None,
    offline: bool = False,
) -> ThreadingHTTPServer:
    store = PulseStore(db_path)
    static_root = docs_dir or DEFAULT_DOCS_DIR

    class BoundHandler(_PulseHandler):
        pass

    BoundHandler.store = store
    BoundHandler.docs_dir = static_root
    BoundHandler.offline = offline
    return ThreadingHTTPServer((host, port), BoundHandler)


def serve_dashboard(
    *,
    host: str = "127.0.0.1",
    port: int = 8787,
    db_path: Path | str | None = None,
    offline: bool = False,
) -> None:
    server = create_server(host=host, port=port, db_path=db_path, offline=offline)
    print(f"KeralaPulse dashboard running at http://{host}:{server.server_port}/ (Ctrl+C to stop)")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()
