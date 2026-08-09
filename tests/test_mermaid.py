"""Unit tests for Mermaid fence rendering (see md2html/mermaid_extension.py).

Run from the project root:
    python -m unittest discover -s tests
"""

from __future__ import annotations

import unittest

from md2html.config import AppConfig
from md2html.converter import MarkdownConverter


class MermaidFenceTests(unittest.TestCase):
    def setUp(self) -> None:
        self.converter = MarkdownConverter(AppConfig())

    def convert(self, text: str) -> str:
        return self.converter.to_fragment(text)

    def test_mermaid_fence_becomes_raw_pre_block(self) -> None:
        text = "```mermaid\nflowchart TD\n  A --> B\n```\n"
        html = self.convert(text)
        self.assertIn('<pre class="mermaid">', html)
        self.assertIn("flowchart TD", html)
        self.assertIn("A --&gt; B", html)  # escaped, not interpreted as HTML

    def test_mermaid_fence_bypasses_codehilite(self) -> None:
        text = "```mermaid\ngraph LR\n  X --> Y\n```\n"
        html = self.convert(text)
        self.assertNotIn("codehilite", html)
        self.assertNotIn("<span", html)  # no Pygments token spans

    def test_mermaid_source_is_html_escaped(self) -> None:
        text = '```mermaid\nA["<script>"]\n```\n'
        html = self.convert(text)
        self.assertIn("&lt;script&gt;", html)
        self.assertNotIn("<script>", html)

    def test_non_mermaid_fence_still_highlighted(self) -> None:
        text = "```python\ndef greet():\n    return 1\n```\n"
        html = self.convert(text)
        self.assertIn("codehilite", html)
        self.assertNotIn('<pre class="mermaid">', html)

    def test_mermaid_fence_surrounded_by_prose(self) -> None:
        text = "Before text.\n\n```mermaid\ngraph TD\n  A --> B\n```\n\nAfter text.\n"
        html = self.convert(text)
        self.assertIn("<p>Before text.</p>", html)
        self.assertIn('<pre class="mermaid">', html)
        self.assertIn("<p>After text.</p>", html)

    def test_mermaid_fence_directly_after_paragraph_no_blank_line(self) -> None:
        text = "Diagram:\n```mermaid\ngraph TD\n  A --> B\n```\n"
        html = self.convert(text)
        self.assertIn('<pre class="mermaid">', html)

    def test_unclosed_mermaid_fence_left_untouched(self) -> None:
        text = "```mermaid\ngraph TD\n  A --> B\n"
        html = self.convert(text)
        self.assertNotIn('<pre class="mermaid">', html)


class MermaidDocumentAssetsTests(unittest.TestCase):
    def setUp(self) -> None:
        self.converter = MarkdownConverter(AppConfig())

    def test_mermaid_script_included_with_toolbar(self) -> None:
        doc = self.converter.render_document(
            "```mermaid\ngraph TD\n  A --> B\n```\n",
            title="Doc",
            include_toolbar=True,
        )
        self.assertIn("window.mermaid", doc)
        self.assertIn("__md2htmlRenderMermaid", doc)

    def test_mermaid_script_included_without_toolbar(self) -> None:
        doc = self.converter.render_document(
            "```mermaid\ngraph TD\n  A --> B\n```\n",
            title="Doc",
            include_toolbar=False,
        )
        self.assertIn("window.mermaid", doc)
        self.assertIn("__md2htmlRenderMermaid", doc)

    def test_mermaid_script_included_even_without_diagram(self) -> None:
        # Present in every document, not just ones that use it, keeping the
        # asset-inclusion decision simple (see plan rationale in converter.py).
        doc = self.converter.render_document("plain text\n", title="Doc")
        self.assertIn("window.mermaid", doc)


if __name__ == "__main__":
    unittest.main()
