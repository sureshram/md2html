"""Unit tests for FileTreeService.

Focused on the security-critical path-traversal guard and the listing
contract (Markdown + dirs only, hidden noise, dirs-before-files, one level
deep / lazy). Uses stdlib unittest + tempfile so no extra dependencies are
needed.

Run from the project root:
    python -m unittest discover -s tests
"""

from __future__ import annotations

import os
import tempfile
import unittest

from md2html.config import AppConfig
from md2html.filetree import FileTreeService


class FileTreeServiceTests(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.root = os.path.realpath(self._tmp.name)
        self.config = AppConfig()
        self.svc = FileTreeService(self.root, self.config)

        # Layout:
        #   root/
        #     Zeta.md          (markdown)
        #     alpha.md         (markdown)
        #     notes.txt        (non-markdown -> hidden)
        #     .hidden.md       (dotfile -> hidden)
        #     Sub/             (dir)
        #       child.markdown (markdown, only seen when Sub is listed)
        #     node_modules/    (ignored dir)
        #     beta_dir/        (dir)
        self._touch("Zeta.md")
        self._touch("alpha.md")
        self._touch("notes.txt")
        self._touch(".hidden.md")
        os.mkdir(os.path.join(self.root, "Sub"))
        self._touch(os.path.join("Sub", "child.markdown"))
        os.mkdir(os.path.join(self.root, "node_modules"))
        os.mkdir(os.path.join(self.root, "beta_dir"))

    def tearDown(self) -> None:
        self._tmp.cleanup()

    def _touch(self, rel: str) -> None:
        with open(os.path.join(self.root, rel), "w", encoding="utf-8") as fh:
            fh.write("# hi\n")

    # ----- listing -----
    def test_lists_only_markdown_and_dirs_sorted(self) -> None:
        entries = self.svc.list_dir("")
        names = [e["name"] for e in entries]
        # Dirs first (case-insensitive), then markdown files (case-insensitive).
        self.assertEqual(names, ["beta_dir", "Sub", "alpha.md", "Zeta.md"])
        # notes.txt, .hidden.md, node_modules are all hidden.
        self.assertNotIn("notes.txt", names)
        self.assertNotIn(".hidden.md", names)
        self.assertNotIn("node_modules", names)

    def test_is_dir_flag(self) -> None:
        by_name = {e["name"]: e for e in self.svc.list_dir("")}
        self.assertTrue(by_name["Sub"]["isDir"])
        self.assertFalse(by_name["alpha.md"]["isDir"])

    def test_lists_one_level_only(self) -> None:
        # Top level must not contain the nested child; it appears only when the
        # subdirectory itself is listed (lazy expansion).
        top = [e["name"] for e in self.svc.list_dir("")]
        self.assertNotIn("child.markdown", top)
        sub = [e["name"] for e in self.svc.list_dir("Sub")]
        self.assertEqual(sub, ["child.markdown"])

    # ----- path-traversal guard -----
    def test_resolve_root(self) -> None:
        self.assertEqual(self.svc.resolve(""), self.root)
        self.assertEqual(self.svc.resolve("."), self.root)

    def test_rejects_parent_traversal(self) -> None:
        with self.assertRaises(PermissionError):
            self.svc.resolve("../../etc/passwd")

    def test_rejects_absolute_path(self) -> None:
        with self.assertRaises(PermissionError):
            self.svc.resolve("/etc/passwd")

    def test_rejects_symlink_escape(self) -> None:
        # A symlink inside the root that points outside it must not be a usable
        # escape hatch (realpath collapses it, the guard then rejects).
        outside = tempfile.mkdtemp()
        self.addCleanup(lambda: os.rmdir(outside) if os.path.isdir(outside) else None)
        link = os.path.join(self.root, "escape")
        try:
            os.symlink(outside, link)
        except (OSError, NotImplementedError):
            self.skipTest("symlinks not supported on this platform")
        with self.assertRaises(PermissionError):
            self.svc.resolve("escape")


if __name__ == "__main__":
    unittest.main()
