import io
import json
import tempfile
import threading
import unittest
import urllib.error
import urllib.request
from contextlib import redirect_stdout
from pathlib import Path

from keralapulse.cli import main
from keralapulse.server import create_server


class CliAndServerTests(unittest.TestCase):
    def test_cli_snapshot_history_and_check_json(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            db = str(Path(tmp) / "test.db")
            export_file = str(Path(tmp) / "latest.json")

            buf = io.StringIO()
            with redirect_stdout(buf):
                rc = main(["--db", db, "snapshot", "--zone", "kerala", "--offline", "--export", export_file, "--json"])
            self.assertEqual(rc, 0)
            snap = json.loads(buf.getvalue())
            self.assertEqual(snap["saved_count"], 8)
            self.assertTrue(Path(export_file).is_file())

            buf_hist = io.StringIO()
            with redirect_stdout(buf_hist):
                rc_hist = main(["--db", db, "history", "kozhikode", "--json"])
            self.assertEqual(rc_hist, 0)
            hist = json.loads(buf_hist.getvalue())
            self.assertEqual(hist["station"]["code"], "CLT")
            self.assertEqual(len(hist["history"]), 1)

    def test_server_serves_latest_and_history_endpoints(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            db = Path(tmp) / "srv.db"
            server = create_server(port=0, db_path=db, offline=True)
            thread = threading.Thread(target=server.serve_forever, daemon=True)
            thread.start()
            try:
                base = f"http://127.0.0.1:{server.server_port}"
                with urllib.request.urlopen(f"{base}/api/latest?zone=kerala") as resp:
                    self.assertEqual(resp.status, 200)
                    data = json.loads(resp.read().decode("utf-8"))
                    self.assertEqual(data["station_count"], 8)

                with urllib.request.urlopen(f"{base}/api/history?station=CLT") as resp:
                    self.assertEqual(resp.status, 200)
                    hist = json.loads(resp.read().decode("utf-8"))
                    self.assertEqual(len(hist["history"]), 1)

                with self.assertRaises(urllib.error.HTTPError) as ctx:
                    urllib.request.urlopen(f"{base}/api/history?station=invalid")
                ctx.exception.close()
                self.assertEqual(ctx.exception.code, 400)
            finally:
                server.shutdown()
                server.server_close()
