"""Pure Markdown -> HTML conversion.

This module has a single responsibility: turn Markdown text into an HTML
document held entirely in memory. It never writes files to disk. The CLI and
server layers decide what to do with the produced string.
"""

from __future__ import annotations

import html
import logging
from pathlib import Path

import markdown

from .config import AppConfig
from .list_normalizer import CommonMarkListsExtension
from .mermaid_extension import MermaidExtension

logger = logging.getLogger(__name__)

# Vendored Mermaid browser bundle, inlined into every generated page so
# diagrams render fully offline (see md2html/assets/mermaid.min.js).
_MERMAID_JS = (Path(__file__).parent / "assets" / "mermaid.min.js").read_text(
    encoding="utf-8"
)


# Self-contained page styling. Kept inline so a saved file is a single,
# portable document with no external asset dependencies.
_PAGE_CSS = """
/* Themes are explicit via html[data-theme]. Dark is the default; light remains
   available through the user toggle. */
:root { color-scheme: dark; }
html[data-theme="light"] { color-scheme: light; }
html[data-theme="dark"] { color-scheme: dark; }
* { box-sizing: border-box; }
body {
  margin: 0;
  font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, Helvetica,
               Arial, sans-serif;
  line-height: 1.65;
  color: #1f2328;
  background: #ffffff;
}
.md-content {
  max-width: 860px;
  margin: 0 auto;
  padding: 48px 24px 96px;
}
.md-content h1, .md-content h2 { border-bottom: 1px solid #d0d7de; padding-bottom: .3em; }
.md-content h1, .md-content h2, .md-content h3,
.md-content h4, .md-content h5, .md-content h6 {
  margin-top: 1.6em; margin-bottom: .6em; line-height: 1.25; font-weight: 600;
}
.md-content h1 { font-size: 2em; }
.md-content h2 { font-size: 1.5em; }
.md-content h3 { font-size: 1.25em; }
.md-content h4 { font-size: 1em; }
.md-content h5 { font-size: .875em; }
.md-content h6 { font-size: .85em; color: #57606a; }
.md-content p,
.md-content ul,
.md-content ol {
  margin-top: 0;
  margin-bottom: 16px;
}
.md-content ul,
.md-content ol {
  padding-left: 2em;
}
.md-content ul { list-style-type: disc; }
.md-content ul ul { list-style-type: circle; }
.md-content ul ul ul { list-style-type: square; }
.md-content ol { list-style-type: decimal; }
.md-content li {
  margin: .25em 0;
  padding-left: .25em;
}
.md-content li::marker { color: #57606a; }
.md-content li > p { margin: 16px 0; }
.md-content li > ul,
.md-content li > ol {
  margin-top: .25em;
  margin-bottom: .25em;
}
.md-content code {
  background: rgba(175,184,193,.2);
  padding: .2em .4em; border-radius: 6px;
  font-size: 85%;
  font-family: ui-monospace, SFMono-Regular, "SF Mono", Menlo, Consolas, monospace;
}
.md-content pre {
  background: #f6f8fa; padding: 16px; border-radius: 8px; overflow: auto;
}
.md-content pre code { background: transparent; padding: 0; }
.md-content blockquote {
  margin: 0; padding: 0 1em; color: #57606a; border-left: .25em solid #d0d7de;
}
.md-content table { border-collapse: collapse; width: 100%; margin: 1em 0; }
.md-content th, .md-content td { border: 1px solid #d0d7de; padding: 6px 13px; }
.md-content th { background: #f6f8fa; }
.md-content img { max-width: 100%; }
.md-content a { color: #0969da; text-decoration: none; }
.md-content a:hover { text-decoration: underline; }
.admonition { border-left: .25em solid #0969da; background: #ddf4ff;
  padding: .6em 1em; border-radius: 6px; margin: 1em 0; }
.admonition-title { font-weight: 600; margin: 0 0 .3em; }

/* Toolbar with the Save button (injected only for the live preview) */
.md-toolbar {
  position: sticky; top: 0; z-index: 10;
  display: flex; align-items: center; gap: 12px;
  padding: 10px 24px;
  background: #24292f; color: #fff;
  box-shadow: 0 1px 4px rgba(0,0,0,.25);
}
.md-toolbar .md-title { font-size: 14px; opacity: .85; }
.md-toolbar .md-spacer { flex: 1; }
.md-btn {
  cursor: pointer; border: 0; border-radius: 6px;
  padding: 8px 16px; font-size: 14px; font-weight: 600;
  background: #2da44e; color: #fff;
}
.md-btn:hover { background: #2c974b; }
.md-btn:disabled { opacity: .6; cursor: default; }
.md-status { font-size: 13px; opacity: .9; }
/* Secondary (ghost) toolbar button used for the theme toggle */
.md-btn-ghost { background: rgba(255,255,255,.14); }
.md-btn-ghost:hover { background: rgba(255,255,255,.26); }

/* Floating theme toggle for the saved/exported file (no toolbar there) */
.md-theme-fab {
  position: fixed; top: 16px; right: 16px; z-index: 20;
  cursor: pointer; border: 1px solid #d0d7de; border-radius: 999px;
  padding: 8px 14px; font-size: 13px; font-weight: 600;
  background: #ffffff; color: #24292f;
  box-shadow: 0 1px 4px rgba(0,0,0,.18);
}
.md-theme-fab:hover { box-shadow: 0 2px 8px rgba(0,0,0,.25); }

/* ---- Black (dark) theme ---- */
html[data-theme="dark"] body { background: #000000; color: #e6edf3; }
html[data-theme="dark"] .md-content h1,
html[data-theme="dark"] .md-content h2 { border-color: #30363d; }
html[data-theme="dark"] .md-content h6,
html[data-theme="dark"] .md-content li::marker { color: #9aa4ad; }
html[data-theme="dark"] .md-content code { background: rgba(110,118,129,.25); }
html[data-theme="dark"] .md-content pre {
  background: #0d1117; border: 1px solid #30363d;
}
html[data-theme="dark"] .md-content blockquote {
  color: #9aa4ad; border-color: #30363d;
}
html[data-theme="dark"] .md-content th { background: #0d1117; }
html[data-theme="dark"] .md-content th,
html[data-theme="dark"] .md-content td { border-color: #30363d; }
html[data-theme="dark"] .md-content a { color: #58a6ff; }
html[data-theme="dark"] .admonition { background: #0d1117; border-color: #1f6feb; }
html[data-theme="dark"] .md-theme-fab {
  background: #161b22; color: #e6edf3; border-color: #30363d;
}
"""


# Client-side script powering the "Save to HTML" button. It asks the user where
# to save (same location vs. somewhere else), then POSTs to the server's /save
# endpoint. Injected only into the live preview, never into the saved file.
_TOOLBAR_JS = """
(function () {
  const btn = document.getElementById('md-save-btn');
  const status = document.getElementById('md-save-status');
  if (!btn) return;

  const defaultPath = btn.dataset.defaultPath || '';
  const source = btn.dataset.source || '';

  btn.addEventListener('click', async function () {
    // Ask the user: same location (default) or somewhere else.
    const sameLocation = window.confirm(
      'Save to the same location as the Markdown file?\\n\\n' +
      'OK  = save here:\\n' + defaultPath + '\\n\\n' +
      'Cancel = choose a different location.'
    );

    let targetPath = defaultPath;
    if (!sameLocation) {
      const chosen = window.prompt('Enter the full path to save the HTML file:', defaultPath);
      if (chosen === null) {            // user dismissed the prompt
        setStatus('Save cancelled.');
        return;
      }
      targetPath = chosen.trim();
      if (!targetPath) {
        setStatus('Save cancelled (empty path).');
        return;
      }
    }

    btn.disabled = true;
    setStatus('Saving…');
    try {
      const resp = await fetch('/api/save', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ source: source, path: targetPath })
      });
      const data = await resp.json();
      if (resp.ok && data.ok) {
        setStatus('Saved to ' + data.path);
      } else {
        setStatus('Error: ' + (data.error || ('HTTP ' + resp.status)));
      }
    } catch (err) {
      setStatus('Error: ' + err.message);
    } finally {
      btn.disabled = false;
    }
  });

  function setStatus(msg) { if (status) status.textContent = msg; }
})();
"""


# Runs in <head> before the body paints so the saved theme is applied with no
# flash of the wrong theme. Defaults to dark when nothing is stored.
_THEME_INIT_JS = """
(function () {
  try {
    var t = localStorage.getItem('md2html-theme');
    document.documentElement.setAttribute('data-theme', t === 'light' ? 'light' : 'dark');
  } catch (e) {
    document.documentElement.setAttribute('data-theme', 'dark');
  }
})();
"""

# Wires up every element marked with [data-theme-toggle] (the toolbar button in
# the preview and the floating button in the exported file). Persists the choice.
_THEME_TOGGLE_JS = """
(function () {
  function current() {
    return document.documentElement.getAttribute('data-theme') === 'dark' ? 'dark' : 'light';
  }
  function apply(theme) {
    document.documentElement.setAttribute('data-theme', theme);
    try { localStorage.setItem('md2html-theme', theme); } catch (e) {}
    document.querySelectorAll('[data-theme-toggle]').forEach(function (btn) {
      btn.textContent = theme === 'dark' ? '\\u2600 Light' : '\\u263E Dark';
    });
  }
  apply(current());  // sync button labels with the active theme
  document.addEventListener('click', function (e) {
    var btn = e.target.closest ? e.target.closest('[data-theme-toggle]') : null;
    if (!btn) return;
    apply(current() === 'dark' ? 'light' : 'dark');
  });
})();
"""


# Initializes Mermaid on load and renders any `.mermaid` blocks produced by
# MermaidExtension. Re-runs on theme toggle so diagrams re-theme along with
# the rest of the page, and again after AJAX fragment swaps (directory mode,
# wired up in browser.py's _TREE_JS) since those swaps bypass page load.
_MERMAID_INIT_JS = """
(function () {
  if (!window.mermaid) return;

  function mermaidTheme() {
    return document.documentElement.getAttribute('data-theme') === 'light' ? 'default' : 'dark';
  }

  function renderDiagrams(scopeSelector) {
    window.mermaid.initialize({ startOnLoad: false, theme: mermaidTheme() });
    window.mermaid.run({ querySelector: (scopeSelector || '.mermaid') });
  }

  // Exposed so directory-mode's fragment swap (browser.py's _TREE_JS) can
  // re-render diagrams in newly-injected content without duplicating the
  // theme-selection logic.
  window.__md2htmlRenderMermaid = renderDiagrams;

  renderDiagrams();

  document.addEventListener('click', function (e) {
    var btn = e.target.closest ? e.target.closest('[data-theme-toggle]') : null;
    if (!btn) return;
    // Theme attribute is updated synchronously by THEME_TOGGLE_JS's own
    // click handler; re-render on the next tick so it sees the new theme.
    setTimeout(function () { renderDiagrams(); }, 0);
  });
})();
"""


# Public aliases so other components (e.g. the directory-mode app shell in
# browser.py) can embed the shared page styling and theme behaviour without
# duplicating it. Conversion logic stays the single responsibility of this
# module; these are presentation assets it owns.
PAGE_CSS = _PAGE_CSS
THEME_INIT_JS = _THEME_INIT_JS
THEME_TOGGLE_JS = _THEME_TOGGLE_JS
MERMAID_JS = _MERMAID_JS
MERMAID_INIT_JS = _MERMAID_INIT_JS


class MarkdownConverter:
    """Converts Markdown text to a complete, self-contained HTML document.

    All work happens in memory; no files are written here.
    """

    def __init__(self, config: AppConfig):
        self._config = config

    def to_fragment(self, markdown_text: str) -> str:
        """Convert Markdown to the inner HTML body fragment.

        A fresh Markdown instance is used per call so internal state (such as
        the footnote/toc registries) never leaks between conversions.
        """
        if markdown_text is None:
            raise ValueError("markdown_text must not be None")

        extensions: list = list(self._config.markdown_extensions)
        if self._config.normalize_commonmark_lists:
            # Accept CommonMark/Obsidian-style lists that Python-Markdown's
            # stricter rules would otherwise render as plain paragraphs.
            extensions.append(CommonMarkListsExtension())
        # Render ```mermaid fences as diagrams instead of highlighted text.
        extensions.append(MermaidExtension())

        md = markdown.Markdown(
            extensions=extensions,
            extension_configs=self._config.markdown_extension_configs,
            output_format="html",
        )
        fragment = md.convert(markdown_text)
        logger.debug("Converted %d chars of Markdown into %d chars of HTML",
                     len(markdown_text), len(fragment))
        return fragment

    def render_document(
        self,
        markdown_text: str,
        title: str,
        include_toolbar: bool = False,
        default_save_path: str = "",
        source: str = "",
    ) -> str:
        """Render a full HTML document.

        Args:
            markdown_text: the raw Markdown source.
            title: document <title> (usually the source file name).
            include_toolbar: when True, inject the Save toolbar + script. This is
                used for the live browser preview only; the exported file is
                rendered with include_toolbar=False so it stays clean.
            default_save_path: absolute path proposed to the user when saving.
            source: root-relative path of the Markdown source, embedded on the
                Save button so the server can re-render the clean export.
        """
        fragment = self.to_fragment(markdown_text)
        safe_title = html.escape(title)

        # The theme toggle is always present. In the preview it lives in the
        # toolbar; in the exported file it is a small floating button.
        theme_toggle_btn = (
            '<button class="md-btn md-btn-ghost" data-theme-toggle '
            'title="Toggle light/dark theme">☀ Light</button>'
        )

        body_top = ""        # toolbar (preview) or floating toggle (export)
        scripts = (
            f"<script>{_THEME_TOGGLE_JS}</script>"
            f"<script>{_MERMAID_JS}</script>"
            f"<script>{_MERMAID_INIT_JS}</script>"
        )
        if include_toolbar:
            body_top = (
                '<div class="md-toolbar">'
                f'<span class="md-title">{safe_title}</span>'
                '<span class="md-spacer"></span>'
                '<span class="md-status" id="md-save-status"></span>'
                f'{theme_toggle_btn}'
                '<button class="md-btn" id="md-save-btn" '
                f'data-default-path="{html.escape(default_save_path, quote=True)}" '
                f'data-source="{html.escape(source, quote=True)}">'
                'Save to HTML</button>'
                '</div>'
            )
            scripts = f"<script>{_TOOLBAR_JS}</script>" + scripts
        else:
            # Exported file: clean of the Save toolbar, but still theme-switchable.
            body_top = (
                '<button class="md-theme-fab" data-theme-toggle '
                'title="Toggle light/dark theme">☀ Light</button>'
            )

        return (
            "<!DOCTYPE html>\n"
            '<html lang="en">\n'
            "<head>\n"
            '<meta charset="utf-8">\n'
            '<meta name="viewport" content="width=device-width, initial-scale=1">\n'
            f"<title>{safe_title}</title>\n"
            f"<style>{_PAGE_CSS}</style>\n"
            f"<script>{_THEME_INIT_JS}</script>\n"
            "</head>\n"
            "<body>\n"
            f"{body_top}\n"
            f'<main class="md-content">\n{fragment}\n</main>\n'
            f"{scripts}\n"
            "</body>\n"
            "</html>\n"
        )
