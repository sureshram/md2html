"""Command line entry point for md2html.

Usage:
    md2html README.md
    md2html notes.md --port 8000 --no-browser

The flow:
    1. Inspect the argument: a Markdown file (single-file mode) or a directory
       (tree-navigator mode).
    2. Convert Markdown to HTML entirely in memory (no .html file is written).
    3. Start a local HTTP server serving the cached HTML / navigator shell.
    4. Open the default browser. A "Save to HTML" button asks where to save and
       writes the file via the server.
"""

from __future__ import annotations

import argparse
import logging
import os
import sys
import threading
import webbrowser

from . import __version__
from .config import AppConfig
from .services import AppService
from .server import PreviewServer

logger = logging.getLogger("md2html")


def _build_arg_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="md2html",
        description="Convert a Markdown file to HTML and preview it in your browser.",
    )
    parser.add_argument(
        "path",
        help="Path to a Markdown file to render, or a directory to browse.",
    )
    parser.add_argument(
        "--host", default=AppConfig().host,
        help="Host/interface to bind the preview server to (default: 127.0.0.1).",
    )
    parser.add_argument(
        "--port", type=int, default=AppConfig().port,
        help="Port for the preview server (default: 0 = pick a free port).",
    )
    parser.add_argument(
        "--no-browser", action="store_true",
        help="Do not automatically open the browser; just print the URL.",
    )
    parser.add_argument(
        "-v", "--verbose", action="store_true",
        help="Enable debug logging.",
    )
    parser.add_argument(
        "--version", action="version", version=f"md2html {__version__}",
    )
    return parser


def _configure_logging(verbose: bool) -> None:
    logging.basicConfig(
        level=logging.DEBUG if verbose else logging.INFO,
        format="%(asctime)s %(levelname)-7s %(name)s: %(message)s",
        datefmt="%H:%M:%S",
    )


def _build_app_service(path: str, config: AppConfig) -> AppService:
    """Inspect the input path and build the matching AppService.

    A directory yields tree-navigator mode; a file yields single-file mode.
    Raises FileNotFoundError/ValueError for invalid input.
    """
    if not os.path.exists(path):
        raise FileNotFoundError(f"Path not found: {path}")

    if os.path.isdir(path):
        root = os.path.realpath(path)
        logger.info("Browsing directory %s", root)
        return AppService(config, root=root, mode="dir")

    if not os.path.isfile(path):
        raise ValueError(f"Not a file or directory: {path}")

    # Single-file mode: root is the file's parent, source is its basename, so
    # the same confined-root machinery (read + save) applies uniformly.
    abs_file = os.path.abspath(path)
    root = os.path.dirname(abs_file)
    rel = os.path.basename(abs_file)
    logger.info("Rendering %s", abs_file)
    return AppService(config, root=root, mode="file", single_file_rel=rel)


def run(argv=None) -> int:
    """Program entry point. Returns a process exit code."""
    args = _build_arg_parser().parse_args(argv)
    _configure_logging(args.verbose)

    config = AppConfig(host=args.host, port=args.port)

    # --- 1. Inspect input + build the application service ---
    try:
        app = _build_app_service(args.path, config)
    except (FileNotFoundError, ValueError) as exc:
        logger.error("%s", exc)
        return 1

    # --- 2. Start server (content is rendered in memory, on demand) ---
    try:
        server = PreviewServer(config.host, config.port, app)
    except OSError as exc:
        logger.error("Could not start server on %s:%s -> %s",
                     config.host, config.port, exc)
        return 1

    url = server.url
    logger.info("Preview ready at %s", url)
    logger.info("Press Ctrl+C to stop.")

    # --- 3. Open browser (slightly delayed so the server is ready) ---
    if not args.no_browser:
        threading.Timer(0.4, lambda: webbrowser.open(url)).start()
    else:
        print(url)

    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print()  # newline after ^C
        logger.info("Interrupted by user.")
    finally:
        server.shutdown()
    return 0


def main() -> None:
    sys.exit(run())


if __name__ == "__main__":
    main()
