"""Application service layer.

This is the business-logic seam the HTTP/API layer (``server.py``) calls into.
It orchestrates the decoupled components — the Markdown converter
(``converter.py``) and the directory lister (``filetree.py``) — without knowing
anything about HTTP. Keeping it here means the transport (HTTP today, something
else tomorrow) can change without touching conversion or listing logic.
"""

from __future__ import annotations

import logging
import os
from typing import Dict, List, Optional, Tuple

from .config import AppConfig
from .converter import MarkdownConverter
from .filetree import FileTreeService

logger = logging.getLogger(__name__)


def _safe_write(target_path: str, data: bytes) -> Tuple[bool, str, Optional[str]]:
    """Write ``data`` to ``target_path``, returning (ok, resolved_path, error).

    Performs basic validation and creates parent directories if needed. All
    errors are returned rather than raised so callers can report them to the
    browser gracefully. The target is user-chosen (Save dialog) and therefore
    intentionally not confined to the navigator root.
    """
    if not target_path:
        return False, "", "No destination path provided"

    try:
        resolved = os.path.abspath(os.path.expanduser(target_path))

        if os.path.isdir(resolved):
            return False, resolved, "Destination is a directory, not a file"

        parent = os.path.dirname(resolved)
        if parent and not os.path.isdir(parent):
            os.makedirs(parent, exist_ok=True)

        with open(resolved, "wb") as fh:
            fh.write(data)
        return True, resolved, None
    except PermissionError:
        return False, target_path, "Permission denied"
    except OSError as exc:
        return False, target_path, f"Could not write file: {exc}"


class AppService:
    """Orchestrates conversion + directory listing for the API layer.

    Two modes:
      - ``"file"``: a single Markdown file. ``/`` serves its full preview page.
      - ``"dir"``:  a directory. ``/`` serves the tree-navigator shell and the
        tree/render API endpoints drive it.
    """

    def __init__(self, config: AppConfig, root: str, mode: str,
                 single_file_rel: str = ""):
        if mode not in ("file", "dir"):
            raise ValueError(f"Unknown mode: {mode}")
        self._config = config
        self._converter = MarkdownConverter(config)
        self._filetree = FileTreeService(root, config)
        self._mode = mode
        self._single_file_rel = single_file_rel

    @property
    def mode(self) -> str:
        return self._mode

    @property
    def config(self) -> AppConfig:
        return self._config

    @property
    def root(self) -> str:
        return self._filetree.root

    @property
    def root_name(self) -> str:
        """Display name for the navigator root (its folder name)."""
        return os.path.basename(self._filetree.root) or self._filetree.root

    # ----- directory navigator -----
    def list_tree(self, rel_path: str = "") -> List[Dict[str, object]]:
        """List one directory level (lazy). Delegates to FileTreeService."""
        return self._filetree.list_dir(rel_path)

    def render_markdown(self, rel_path: str) -> Dict[str, str]:
        """Render a Markdown file to an HTML *fragment* for the content pane.

        Returns ``{"title", "html", "savePath"}``. ``savePath`` is the proposed
        default save location (the file's path with an ``.html`` extension).
        """
        target = self._filetree.resolve(rel_path)
        if not os.path.isfile(target):
            raise FileNotFoundError(f"Not a file: {rel_path}")
        if not self._is_markdown(target):
            raise ValueError("Not a Markdown file")

        with open(target, "r", encoding=self._config.encoding) as fh:
            text = fh.read()

        fragment = self._converter.to_fragment(text)
        title = os.path.basename(target)
        save_path = os.path.splitext(target)[0] + ".html"
        logger.info("Rendered %s", rel_path)
        return {"title": title, "html": fragment, "savePath": save_path}

    # ----- single-file mode -----
    def render_single_file_document(self) -> str:
        """Full preview HTML document for single-file mode (served at ``/``)."""
        target = self._filetree.resolve(self._single_file_rel)
        with open(target, "r", encoding=self._config.encoding) as fh:
            text = fh.read()
        title = os.path.basename(target)
        save_path = os.path.splitext(target)[0] + ".html"
        return self._converter.render_document(
            text, title=title, include_toolbar=True,
            default_save_path=save_path, source=self._single_file_rel,
        )

    # ----- saving -----
    def save(self, source_rel: str, target_path: str) -> Tuple[bool, str, Optional[str]]:
        """Render the clean export of ``source_rel`` and write it to ``target``.

        The source is read from within the confined root; the destination is the
        user-chosen path. Returns (ok, resolved_path, error).
        """
        try:
            source = self._filetree.resolve(source_rel)
        except PermissionError as exc:
            return False, "", str(exc)
        if not os.path.isfile(source):
            return False, "", f"Source file not found: {source_rel}"

        try:
            with open(source, "r", encoding=self._config.encoding) as fh:
                text = fh.read()
        except OSError as exc:
            return False, "", f"Could not read source: {exc}"

        title = os.path.basename(source)
        export_html = self._converter.render_document(
            text, title=title, include_toolbar=False,
        )
        data = export_html.encode(self._config.encoding)

        target = target_path.strip() or (os.path.splitext(source)[0] + ".html")
        return _safe_write(target, data)

    # ----- helpers -----
    def _is_markdown(self, path: str) -> bool:
        exts = tuple(e.lower() for e in self._config.markdown_file_extensions)
        return path.lower().endswith(exts)
