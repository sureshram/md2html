"""Mermaid fenced-code interception for Python-Markdown.

By default, Python-Markdown's ``fenced_code`` extension routes every fenced
code block through ``codehilite`` (Pygments) for syntax highlighting. Pygments
has no ``mermaid`` lexer, so a ` ```mermaid ` fence would otherwise render as
plain highlighted text instead of a diagram.

This module provides a preprocessor that recognizes ` ```mermaid ` fences and
stashes them as raw ``<pre class="mermaid">`` blocks *before* ``fenced_code``
sees them, so Mermaid's client-side JS (loaded separately by the converter)
can find and render them via ``mermaid.run()``. All other fences pass through
untouched and continue to be handled by ``fenced_code``/``codehilite`` as
before.
"""

from __future__ import annotations

import html
import logging
import re
from typing import List

from markdown import Markdown
from markdown.extensions import Extension
from markdown.preprocessors import Preprocessor

logger = logging.getLogger(__name__)

# Matches the opening fence of a mermaid block, e.g. ```mermaid or ~~~mermaid.
_MERMAID_OPEN_RE = re.compile(
    r"^(?P<indent>[ ]{0,3})(?P<fence>`{3,}|~{3,})[ ]*mermaid[ ]*$"
)

# Priority must be higher than fenced_code's (25) so this preprocessor runs
# first and removes mermaid fences before fenced_code/codehilite see them.
_PREPROCESSOR_PRIORITY = 27


class _MermaidFencePreprocessor(Preprocessor):
    """Rewrites ` ```mermaid ` fences into stashed raw HTML blocks."""

    def run(self, lines: List[str]) -> List[str]:
        out: List[str] = []
        i = 0
        n = len(lines)
        while i < n:
            m = _MERMAID_OPEN_RE.match(lines[i])
            if not m:
                out.append(lines[i])
                i += 1
                continue

            fence_char = m.group("fence")[0]
            fence_len = len(m.group("fence"))
            close_re = re.compile(
                r"^[ ]{0,3}" + re.escape(fence_char) + "{" + str(fence_len) + ",}[ ]*$"
            )

            body: List[str] = []
            j = i + 1
            closed = False
            while j < n:
                if close_re.match(lines[j]):
                    closed = True
                    break
                body.append(lines[j])
                j += 1

            if not closed:
                # No matching close fence found; treat as ordinary content so
                # nothing is silently dropped.
                out.append(lines[i])
                i += 1
                continue

            source = "\n".join(body)
            escaped = html.escape(source)
            placeholder = self.md.htmlStash.store(
                f'<pre class="mermaid">{escaped}</pre>'
            )
            # Surround with blank lines so the placeholder is always treated
            # as its own block, matching fenced_code's own stashing behavior
            # (see FencedBlockPreprocessor.run, which inserts '\n{placeholder}\n').
            out.append("")
            out.append(placeholder)
            out.append("")
            i = j + 1

        return out


class MermaidExtension(Extension):
    """Registers the mermaid fence preprocessor."""

    def extendMarkdown(self, md: Markdown) -> None:
        md.preprocessors.register(
            _MermaidFencePreprocessor(md), "mermaid_fence", _PREPROCESSOR_PRIORITY
        )
