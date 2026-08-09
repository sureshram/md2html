"""Fast, lazy directory listing for the tree navigator.

Single responsibility: given a confined root directory, list the children of one
directory level on demand. This is the backend half of the "directory listing"
component; the frontend half lives in ``browser.py``.

Design / performance notes:
  - Listing is done with ``os.scandir`` (PEP 471). Each ``DirEntry`` answers
    ``is_dir()`` / ``is_file()`` from the single ``readdir`` syscall via the
    cached ``d_type`` on macOS/Linux, so no extra ``stat()`` per entry. This is
    the fast path for directory iteration and beats ``os.listdir`` +
    ``os.path.isdir`` or ``pathlib.iterdir``.
  - Only one level is listed per call (lazy / progressive loading). The tree is
    never walked recursively up front, keeping every expand O(children).

Security:
  - All access is confined to ``root``. A requested relative path is resolved
    with ``os.path.realpath`` (which also collapses symlinks) and rejected if it
    escapes the root. This blocks path-traversal (``../../etc/passwd``) and
    symlink-escape attacks (OWASP A01: Broken Access Control / path traversal).
"""

from __future__ import annotations

import logging
import os
from typing import Dict, List

from .config import AppConfig

logger = logging.getLogger(__name__)


class FileTreeService:
    """Lists a single directory level within a confined root, on demand."""

    def __init__(self, root: str, config: AppConfig):
        # realpath resolves symlinks so the confinement boundary is canonical.
        self._root = os.path.realpath(root)
        self._config = config
        self._md_exts = tuple(e.lower() for e in config.markdown_file_extensions)
        self._ignored = set(config.ignored_names)

    @property
    def root(self) -> str:
        """The canonical (symlink-resolved) confinement root."""
        return self._root

    def resolve(self, rel_path: str) -> str:
        """Resolve a root-relative path to an absolute path inside the root.

        Raises PermissionError if the resolved path escapes the root (path
        traversal or symlink escape). An empty/'.' path resolves to the root.
        """
        rel_path = (rel_path or "").strip()
        # Reject absolute inputs outright; everything is relative to the root.
        if os.path.isabs(rel_path):
            raise PermissionError("Absolute paths are not allowed")

        candidate = os.path.realpath(os.path.join(self._root, rel_path))
        if candidate != self._root and not candidate.startswith(self._root + os.sep):
            logger.warning("Rejected out-of-root path request: %r", rel_path)
            raise PermissionError("Path escapes the root directory")
        return candidate

    def list_dir(self, rel_path: str = "") -> List[Dict[str, object]]:
        """List the immediate children of one directory level.

        Returns a list of ``{"name", "path", "isDir"}`` dicts: directories
        first, then Markdown files, each group sorted case-insensitively. Only
        directories and Markdown files are included; dotfiles and configured
        ignored names are hidden.
        """
        target = self.resolve(rel_path)
        if not os.path.isdir(target):
            raise NotADirectoryError(f"Not a directory: {rel_path or '.'}")

        dirs: List[Dict[str, object]] = []
        files: List[Dict[str, object]] = []

        with os.scandir(target) as it:
            for entry in it:
                name = entry.name
                if self._is_hidden(name):
                    continue
                rel = os.path.relpath(entry.path, self._root)
                # follow_symlinks=False keeps the d_type fast path and avoids
                # following symlinks out of the tree during classification.
                if entry.is_dir(follow_symlinks=False):
                    dirs.append({"name": name, "path": rel, "isDir": True})
                elif entry.is_file(follow_symlinks=False) and self._is_markdown(name):
                    files.append({"name": name, "path": rel, "isDir": False})

                if len(dirs) + len(files) >= self._config.max_entries_per_dir:
                    logger.warning(
                        "Directory %s exceeds max_entries_per_dir=%d; truncating",
                        rel_path or ".", self._config.max_entries_per_dir,
                    )
                    break

        dirs.sort(key=lambda e: str(e["name"]).lower())
        files.sort(key=lambda e: str(e["name"]).lower())
        logger.debug("Listed %s: %d dirs, %d markdown files",
                     rel_path or ".", len(dirs), len(files))
        return dirs + files

    # ----- helpers -----
    def _is_hidden(self, name: str) -> bool:
        return name.startswith(".") or name in self._ignored

    def _is_markdown(self, name: str) -> bool:
        return name.lower().endswith(self._md_exts)
