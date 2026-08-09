"""Local HTTP/API layer.

A thin transport over :class:`~md2html.services.AppService`. It parses requests,
delegates all work to the service, and serializes responses. It holds no
business logic of its own — conversion lives in ``converter.py``, directory
listing in ``filetree.py``, orchestration in ``services.py``.

Routes:
  GET  /                       -> single-file preview (file mode) or shell (dir mode)
  GET  /api/tree?path=<rel>    -> JSON listing of one directory level (dir mode)
  GET  /api/render?path=<rel>  -> JSON {title, html, savePath} for a Markdown file
  GET  /healthz                -> "ok"
  POST /api/save               -> {source, path} -> writes clean export to disk

The server binds to localhost only; it is a personal, single-user tool.
"""

from __future__ import annotations

import json
import logging
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Optional, Tuple
from urllib.parse import parse_qs, urlsplit

from . import browser
from .services import AppService

logger = logging.getLogger(__name__)

# Cap the size of a /api/save request body to avoid unbounded memory use.
_MAX_BODY_BYTES = 64 * 1024


def _make_handler(app: AppService, shell_html: Optional[bytes]):
    """Build a request handler class bound to the given application service."""

    class _Handler(BaseHTTPRequestHandler):
        # Quiet the default noisy stderr logging; route through our logger.
        def log_message(self, format: str, *args) -> None:  # noqa: A002,N802
            logger.debug("%s - %s", self.address_string(), format % args)

        # ----- GET -----
        def do_GET(self) -> None:  # noqa: N802
            parts = urlsplit(self.path)
            route = parts.path

            if route in ("/", "/index.html"):
                self._serve_root()
            elif route == "/api/tree":
                self._serve_tree(self._query_path(parts.query))
            elif route == "/api/render":
                self._serve_render(self._query_path(parts.query))
            elif route == "/healthz":
                self._send_bytes(200, "text/plain; charset=utf-8", b"ok")
            else:
                self._send_json(404, {"ok": False, "error": "Not found"})

        # ----- POST -----
        def do_POST(self) -> None:  # noqa: N802
            if urlsplit(self.path).path != "/api/save":
                self._send_json(404, {"ok": False, "error": "Not found"})
                return

            body = self._read_body()
            if body is None:
                self._send_json(413, {"ok": False, "error": "Request body too large"})
                return
            try:
                payload = json.loads(body or b"{}")
            except json.JSONDecodeError:
                self._send_json(400, {"ok": False, "error": "Invalid JSON body"})
                return

            source = (payload.get("source") or "").strip()
            target = (payload.get("path") or "").strip()
            ok, resolved, error = app.save(source, target)
            if ok:
                logger.info("Saved HTML to %s", resolved)
                self._send_json(200, {"ok": True, "path": resolved})
            else:
                logger.error("Failed to save HTML (source=%r): %s", source, error)
                self._send_json(400, {"ok": False, "error": error})

        # ----- route handlers -----
        def _serve_root(self) -> None:
            if app.mode == "dir":
                self._send_bytes(200, "text/html; charset=utf-8", shell_html or b"")
            else:
                doc = app.render_single_file_document().encode("utf-8")
                self._send_bytes(200, "text/html; charset=utf-8", doc)

        def _serve_tree(self, rel_path: str) -> None:
            if app.mode != "dir":
                self._send_json(404, {"ok": False, "error": "Not in directory mode"})
                return
            try:
                entries = app.list_tree(rel_path)
                self._send_json(200, {"ok": True, "path": rel_path, "entries": entries})
            except PermissionError as exc:
                self._send_json(403, {"ok": False, "error": str(exc)})
            except (NotADirectoryError, FileNotFoundError) as exc:
                self._send_json(404, {"ok": False, "error": str(exc)})

        def _serve_render(self, rel_path: str) -> None:
            try:
                result = app.render_markdown(rel_path)
                self._send_json(200, {"ok": True, **result})
            except PermissionError as exc:
                self._send_json(403, {"ok": False, "error": str(exc)})
            except (FileNotFoundError, ValueError) as exc:
                self._send_json(404, {"ok": False, "error": str(exc)})
            except OSError as exc:
                self._send_json(400, {"ok": False, "error": f"Could not read file: {exc}"})

        # ----- helpers -----
        @staticmethod
        def _query_path(query: str) -> str:
            return (parse_qs(query).get("path", [""])[0] or "").strip()

        def _read_body(self) -> Optional[bytes]:
            try:
                length = int(self.headers.get("Content-Length", 0))
            except (TypeError, ValueError):
                length = 0
            if length > _MAX_BODY_BYTES:
                return None
            if length <= 0:
                return b""
            return self.rfile.read(length)

        def _send_bytes(self, status: int, content_type: str, body: bytes) -> None:
            self.send_response(status)
            self.send_header("Content-Type", content_type)
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def _send_json(self, status: int, obj: dict) -> None:
            self._send_bytes(status, "application/json; charset=utf-8",
                             json.dumps(obj).encode("utf-8"))

    return _Handler


class PreviewServer:
    """Owns the ThreadingHTTPServer lifecycle."""

    def __init__(self, host: str, port: int, app: AppService):
        # The directory shell is static for the process lifetime; build it once.
        shell_html = (
            browser.build_shell(app.root_name, app.config).encode("utf-8")
            if app.mode == "dir" else None
        )
        handler_cls = _make_handler(app, shell_html)
        self._httpd = ThreadingHTTPServer((host, port), handler_cls)
        self._thread: Optional[threading.Thread] = None

    @property
    def address(self) -> Tuple[str, int]:
        """The actual (host, port) the server is bound to."""
        host, port = self._httpd.server_address[0], self._httpd.server_address[1]
        if isinstance(host, (bytes, bytearray)):
            host = host.decode("ascii")
        return str(host), int(port)

    @property
    def url(self) -> str:
        host, port = self.address
        return f"http://{host}:{port}/"

    def start_background(self) -> None:
        """Start serving on a daemon thread (non-blocking)."""
        self._thread = threading.Thread(
            target=self._httpd.serve_forever, name="md2html-server", daemon=True
        )
        self._thread.start()
        logger.info("Preview server listening on %s", self.url)

    def serve_forever(self) -> None:
        """Block the calling thread serving requests until interrupted."""
        self._httpd.serve_forever()

    def shutdown(self) -> None:
        logger.info("Shutting down preview server")
        self._httpd.shutdown()
        self._httpd.server_close()
