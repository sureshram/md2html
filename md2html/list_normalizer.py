"""CommonMark-style list normalization for Python-Markdown.

Obsidian (and most modern editors) follow CommonMark list rules, while
Python-Markdown predates CommonMark and is stricter in two ways that break
real-world notes:

1. A list must be preceded by a blank line. In CommonMark a list may start
   on the line directly after a paragraph ("Evidence:\n- item").
2. Nested lists must be indented 4 spaces. In CommonMark a child item only
   needs to reach the parent's content column (2 spaces under "- ",
   3 spaces under "1. ").

This module provides a preprocessor extension that rewrites the incoming
Markdown lines to satisfy Python-Markdown without changing document meaning:
it inserts the missing blank line before lists that interrupt a paragraph and
rescales list indentation to 4 spaces per nesting level. Fenced code blocks
are passed through untouched.

The CommonMark restriction on interrupting paragraphs is honoured: an ordered
list only interrupts a paragraph when it starts at 1, and an empty item never
does. This avoids mangling prose such as a wrapped line starting with
"1969. It was a good year."
"""

from __future__ import annotations

import logging
import re
from typing import List, Tuple

from markdown import Markdown
from markdown.extensions import Extension
from markdown.preprocessors import Preprocessor

logger = logging.getLogger(__name__)

# A list item: optional indent, a bullet (-, *, +) or ordered marker (1. / 1)),
# at least one space, then the item text.
_LIST_ITEM_RE = re.compile(
    r"^(?P<indent>[ ]*)(?P<marker>[-*+]|\d{1,9}[.)])(?P<sep>[ ]+)(?P<rest>.*)$"
)
# Thematic breaks like "---" / "* * *" would otherwise look like list items.
_HR_RE = re.compile(r"^[ ]{0,3}((\*[ ]*){3,}|(-[ ]*){3,}|(_[ ]*){3,})$")
_FENCE_RE = re.compile(r"^[ ]{0,3}(?P<fence>`{3,}|~{3,})")

# Priority puts this after normalize_whitespace (30, so tabs are already
# expanded) and before fenced_code (25).
_PREPROCESSOR_PRIORITY = 26


class _ListNormalizer(Preprocessor):
    """Rewrites lines so CommonMark-style lists parse under Python-Markdown."""

    def run(self, lines: List[str]) -> List[str]:
        out: List[str] = []
        # Stack of open list items as (marker_col, content_col) in ORIGINAL
        # source columns; its size after placing an item is that item's
        # nesting depth + 1.
        stack: List[Tuple[int, int]] = []
        fence: Tuple[str, int] | None = None  # (fence char, length) when inside
        last = "blank"  # last emitted line kind: blank | para | list

        for line in lines:
            # --- fenced code blocks pass through untouched ---
            if fence is not None:
                out.append(line)
                m = _FENCE_RE.match(line)
                if (m and m.group("fence")[0] == fence[0]
                        and len(m.group("fence")) >= fence[1]
                        and not line.strip(" ").strip(fence[0])):
                    fence = None
                    last = "para"
                continue
            m = _FENCE_RE.match(line)
            if m:
                out.append(line)
                fence = (m.group("fence")[0], len(m.group("fence")))
                last = "para"
                continue

            if not line.strip():
                out.append(line)
                last = "blank"
                continue

            item = _LIST_ITEM_RE.match(line)
            if item and not _HR_RE.match(line):
                indent = len(item.group("indent"))
                marker = item.group("marker")
                ordered = marker[0].isdigit()

                # 4+ spaces of indent outside any list is an indented code
                # block, not a list item.
                if not stack and indent >= 4:
                    out.append(line)
                    last = "para"
                    continue

                if not stack and last == "para":
                    # CommonMark: a list may interrupt a paragraph, but an
                    # ordered list only when numbered 1, and never with an
                    # empty first item.
                    starts_at_one = (not ordered) or marker[:-1] == "1"
                    if not (starts_at_one and item.group("rest").strip()):
                        out.append(line)  # keep as paragraph text
                        last = "para"
                        continue
                    out.append("")  # the blank line Python-Markdown needs

                # Unwind the stack to this item's level. An item is a child
                # of the top entry when indented to its content column, and a
                # sibling when aligned with its marker column.
                while stack and indent < stack[-1][1]:
                    sibling = indent >= stack[-1][0]
                    stack.pop()
                    if sibling:
                        break
                depth = len(stack)
                content_col = indent + len(marker) + len(item.group("sep"))
                stack.append((indent, content_col))

                # Python-Markdown only recognises "N." ordered markers.
                if ordered and marker.endswith(")"):
                    marker = marker[:-1] + "."
                out.append(" " * (4 * depth) + marker + " " + item.group("rest"))
                last = "list"
                continue

            # --- ordinary text line ---
            if stack:
                indent = len(line) - len(line.lstrip(" "))
                if last == "blank":
                    # After a blank line the text either continues an open
                    # item (indented to its content column) or ends the list.
                    while stack and indent < stack[-1][1]:
                        stack.pop()
                    if stack:
                        out.append(" " * (4 * len(stack)) + line.lstrip(" "))
                        last = "para"
                        continue
                elif indent >= stack[-1][1]:
                    # Indented continuation directly under the deepest item.
                    out.append(" " * (4 * len(stack)) + line.lstrip(" "))
                    last = "para"
                    continue
                else:
                    # Lazy continuation: legal at any lesser indent, and
                    # Python-Markdown already handles it. Keep the stack.
                    out.append(line)
                    last = "para"
                    continue

            out.append(line)
            last = "para"

        if len(out) != len(lines):
            logger.debug(
                "List normalization inserted %d blank line(s)",
                len(out) - len(lines),
            )
        return out


class CommonMarkListsExtension(Extension):
    """Registers the list normalizer as a Markdown preprocessor."""

    def extendMarkdown(self, md: Markdown) -> None:
        md.preprocessors.register(
            _ListNormalizer(md), "commonmark_lists", _PREPROCESSOR_PRIORITY
        )
