"""Application configuration.

Per project conventions, all non-secret application configuration lives here.
There are no secrets in this tool, so no .env file is required. If secrets are
ever introduced, read them from environment variables / a .env file instead of
hard-coding them here.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import List, Tuple


@dataclass(frozen=True)
class AppConfig:
    """Immutable configuration for the md2html application."""

    # --- HTTP server ---
    host: str = "127.0.0.1"
    # 0 lets the OS pick a free port; the CLI may override with --port.
    port: int = 0

    # --- Conversion ---
    # Python-Markdown extensions. These give us fenced code blocks, tables,
    # table of contents, footnotes and syntax-highlight friendly output.
    markdown_extensions: List[str] = field(
        default_factory=lambda: [
            "extra",          # tables, fenced code, footnotes, abbreviations, etc.
            "sane_lists",     # predictable list handling
            "toc",            # heading anchors
            "codehilite",     # CSS classes for code highlighting
            "admonition",     # callout blocks
        ]
    )

    # Options passed to specific extensions.
    markdown_extension_configs: dict = field(
        default_factory=lambda: {
            "codehilite": {"guess_lang": False, "noclasses": False},
        }
    )

    # Rewrite CommonMark/Obsidian-style lists (list directly after a paragraph,
    # 2-space nested indentation) into the stricter form Python-Markdown
    # expects. Without this, such lists render as plain paragraph text.
    normalize_commonmark_lists: bool = True

    # Default character encoding for reading/writing files.
    encoding: str = "utf-8"

    # --- Directory navigator ---
    # File extensions treated as Markdown in the tree navigator (lowercased,
    # leading dot). Only these files are shown and are clickable.
    markdown_file_extensions: Tuple[str, ...] = (
        ".md", ".markdown", ".mdown", ".mkd",
    )

    # Directory/file names hidden from the tree navigator. Any name beginning
    # with a dot is also hidden (see FileTreeService). These are common noise
    # directories that would otherwise clutter the listing.
    ignored_names: Tuple[str, ...] = (
        ".git", ".venv", "venv", "node_modules", "__pycache__",
        ".idea", ".vscode", ".DS_Store", ".pytest_cache", ".mypy_cache",
    )

    # Safety cap on the number of entries returned for a single directory level.
    # Protects against pathological directories with huge numbers of children.
    max_entries_per_dir: int = 5000


# A single shared default instance. The CLI builds its own copy with overrides.
DEFAULT_CONFIG = AppConfig()
