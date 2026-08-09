"""Unit tests for MarkdownConverter, focused on CommonMark-style list handling.

Python-Markdown is stricter than CommonMark/Obsidian: it requires a blank
line before a list and 4-space nested indentation. Real-world notes rely on
the looser CommonMark rules, so the converter normalizes them (see
md2html/list_normalizer.py). These tests pin down that behaviour.

Run from the project root:
    python -m unittest discover -s tests
"""

from __future__ import annotations

import unittest

from md2html.config import AppConfig
from md2html.converter import MarkdownConverter


class ListConversionTests(unittest.TestCase):
    def setUp(self) -> None:
        self.converter = MarkdownConverter(AppConfig())

    def convert(self, text: str) -> str:
        return self.converter.to_fragment(text)

    # --- lists interrupting a paragraph (no blank line before the list) ---

    def test_bullet_list_directly_after_paragraph(self) -> None:
        html = self.convert("Evidence:\n- first point\n- second point\n")
        self.assertIn("<ul>", html)
        self.assertEqual(html.count("<li>"), 2)
        self.assertNotIn("- first", html)  # no literal dash left in a <p>

    def test_ordered_list_directly_after_paragraph(self) -> None:
        html = self.convert("**Risks**\n1. first\n2. second\n")
        self.assertIn("<ol>", html)
        self.assertEqual(html.count("<li>"), 2)

    def test_ordered_list_not_starting_at_one_stays_prose(self) -> None:
        # CommonMark: only a "1." list may interrupt a paragraph. A wrapped
        # sentence like this must not become a list.
        html = self.convert("It was\n1969. A good year.\n")
        self.assertNotIn("<ol>", html)

    # --- nested lists with CommonMark (2/3-space) indentation ---

    def test_two_space_nested_ordered_list_in_bullet(self) -> None:
        html = self.convert(
            "- **Catalysts:**\n  1. first catalyst\n  2. second catalyst\n"
        )
        # The <ol> must be nested inside the bullet's <li>.
        self.assertIn("<ul>", html)
        li_start = html.index("<li>")
        self.assertIn("<ol>", html[li_start:html.index("</ul>")])
        self.assertEqual(html.count("<li>"), 3)

    def test_two_space_nested_bullets(self) -> None:
        html = self.convert("- parent\n  - child\n    - grandchild\n")
        self.assertEqual(html.count("<ul>"), 3)
        self.assertEqual(html.count("<li>"), 3)

    def test_three_space_nesting_under_ordered_item(self) -> None:
        html = self.convert("1. parent\n   - child\n")
        self.assertIn("<ol>", html)
        self.assertIn("<ul>", html)

    def test_sibling_after_nested_child_returns_to_parent_level(self) -> None:
        html = self.convert("- a\n  - a1\n- b\n")
        self.assertEqual(html.count("<ul>"), 2)
        self.assertEqual(html.count("<li>"), 3)

    def test_four_space_indentation_still_works(self) -> None:
        html = self.convert("- parent\n    - child\n")
        self.assertEqual(html.count("<ul>"), 2)

    def test_paren_ordered_marker(self) -> None:
        html = self.convert("Steps:\n1) one\n2) two\n")
        self.assertIn("<ol>", html)
        self.assertEqual(html.count("<li>"), 2)

    # --- things that must NOT be treated as lists ---

    def test_thematic_break_is_not_a_list(self) -> None:
        html = self.convert("para\n\n---\n\nafter\n")
        self.assertIn("<hr", html)
        self.assertNotIn("<li>", html)

    def test_bold_line_is_not_a_list(self) -> None:
        html = self.convert("**Daily** tasks\n")
        self.assertNotIn("<li>", html)

    def test_fenced_code_is_untouched(self) -> None:
        text = "```\n- not a list\n  1. also not\n```\n"
        html = self.convert(text)
        self.assertNotIn("<li>", html)
        self.assertIn("- not a list", html)

    def test_dash_lines_inside_fence_do_not_break_fence(self) -> None:
        text = "para\n\n```python\nx = 1\n```\n\n- real item\n"
        html = self.convert(text)
        self.assertEqual(html.count("<li>"), 1)
        self.assertIn("<pre>", html)  # fence rendered as a code block

    # --- continuation content inside list items ---

    def test_indented_continuation_paragraph_stays_in_item(self) -> None:
        html = self.convert("- item one\n\n  continuation of item one\n\n- two\n")
        # continuation must be inside the first <li>, not a top-level <p>
        first_li_end = html.index("</li>")
        self.assertIn("continuation of item one", html[:first_li_end])

    def test_lazy_continuation_line(self) -> None:
        html = self.convert("- item text\nwraps onto next line\n- second\n")
        self.assertEqual(html.count("<li>"), 2)
        self.assertIn("wraps onto next line", html)

    def test_normalization_can_be_disabled(self) -> None:
        converter = MarkdownConverter(AppConfig(normalize_commonmark_lists=False))
        html = converter.to_fragment("Evidence:\n- first point\n")
        self.assertNotIn("<ul>", html)  # legacy strict behaviour preserved

    # --- general converter contract ---

    def test_none_input_raises(self) -> None:
        with self.assertRaises(ValueError):
            self.converter.to_fragment(None)  # type: ignore[arg-type]

    def test_table_still_renders(self) -> None:
        html = self.convert("| a | b |\n|---|---|\n| 1 | 2 |\n")
        self.assertIn("<table>", html)


if __name__ == "__main__":
    unittest.main()
