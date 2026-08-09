"""Directory-mode app shell (the frontend half of the directory listing).

Builds a single self-contained HTML page with a sidebar tree navigator and a
content pane. Markdown files are rendered server-side and swapped into the pane
as fragments (single-page UX). The tree is loaded lazily: each folder fetches
its children only the first time it is expanded.

This module owns presentation only; all data comes from the JSON API exposed by
``server.py`` / ``AppService`` (``/api/tree``, ``/api/render``, ``/api/save``).
"""

from __future__ import annotations

import html
import logging

from .config import AppConfig
from .converter import MERMAID_INIT_JS, MERMAID_JS, PAGE_CSS, THEME_INIT_JS, THEME_TOGGLE_JS

logger = logging.getLogger(__name__)


# Layout + tree styling for the navigator shell. The Markdown content itself is
# styled by the shared PAGE_CSS; this only adds the app chrome.
_SHELL_CSS = """
html, body { height: 100%; }
.md-app { display: flex; height: 100vh; overflow: hidden; }
.md-sidebar {
  width: 300px; flex: 0 0 300px; overflow: auto;
  background: #f6f8fa; border-right: 1px solid #d0d7de;
}
.md-sidebar-head {
  position: sticky; top: 0; z-index: 1;
  padding: 12px 16px; font-size: 13px; font-weight: 600;
  text-transform: uppercase; letter-spacing: .04em; color: #57606a;
  background: #eaeef2; border-bottom: 1px solid #d0d7de;
  white-space: nowrap; overflow: hidden; text-overflow: ellipsis;
}
.md-main { flex: 1; display: flex; flex-direction: column; overflow: hidden; }
.md-main .md-content { flex: 1; overflow: auto; }
.md-main .md-toolbar { position: static; }
.md-empty { color: #57606a; }

/* Tree */
.md-tree, .md-tree ul { list-style: none; margin: 0; padding: 0; }
.md-tree ul { padding-left: 14px; }
.md-tree { padding: 6px 0 24px; font-size: 14px; }
.md-row {
  display: flex; align-items: center; gap: 6px;
  padding: 4px 16px 4px 8px; cursor: pointer; border-radius: 6px;
  white-space: nowrap; user-select: none;
}
.md-row:hover { background: rgba(175,184,193,.22); }
.md-row.is-active { background: #ddf4ff; font-weight: 600; }
.md-caret {
  display: inline-block; width: 1em; text-align: center;
  transition: transform .12s ease; color: #57606a; flex: 0 0 auto;
}
.md-row.is-open > .md-caret { transform: rotate(90deg); }
.md-icon { flex: 0 0 auto; opacity: .8; }
.md-name { overflow: hidden; text-overflow: ellipsis; }
.md-loading, .md-error { padding: 4px 8px 4px 22px; color: #57606a; font-size: 13px; }
.md-error { color: #cf222e; }

/* Dark theme for the shell chrome */
html[data-theme="dark"] .md-sidebar { background: #0d1117; border-color: #30363d; }
html[data-theme="dark"] .md-sidebar-head {
  background: #161b22; color: #9aa4ad; border-color: #30363d;
}
html[data-theme="dark"] .md-row:hover { background: rgba(110,118,129,.25); }
html[data-theme="dark"] .md-row.is-active { background: #1f6feb33; }
html[data-theme="dark"] .md-caret, html[data-theme="dark"] .md-empty { color: #9aa4ad; }
"""


# Drives the tree navigator: lazy expansion, fragment swap on file click, and
# the Save-to-HTML flow for the active file. Kept as a plain string (no f-string)
# so the braces need no escaping.
_TREE_JS = """
(function () {
  var tree = document.getElementById('md-tree');
  var content = document.getElementById('md-content');
  var docTitle = document.getElementById('md-doc-title');
  var saveBtn = document.getElementById('md-save-btn');
  var saveStatus = document.getElementById('md-save-status');

  var active = { source: '', savePath: '', row: null };

  function api(path, query) {
    var url = path;
    if (query) url += '?path=' + encodeURIComponent(query);
    return fetch(url).then(function (r) {
      return r.json().then(function (data) {
        if (!r.ok || data.ok === false) {
          throw new Error((data && data.error) || ('HTTP ' + r.status));
        }
        return data;
      });
    });
  }

  function makeRow(entry, container) {
    var li = document.createElement('li');
    var row = document.createElement('div');
    row.className = 'md-row';

    var caret = document.createElement('span');
    caret.className = 'md-caret';
    caret.textContent = entry.isDir ? '\\u203A' : '';
    row.appendChild(caret);

    var icon = document.createElement('span');
    icon.className = 'md-icon';
    icon.textContent = entry.isDir ? '\\uD83D\\uDCC1' : '\\uD83D\\uDCC4';
    row.appendChild(icon);

    var name = document.createElement('span');
    name.className = 'md-name';
    name.textContent = entry.name;
    row.appendChild(name);

    li.appendChild(row);

    if (entry.isDir) {
      var childUl = document.createElement('ul');
      childUl.style.display = 'none';
      li.appendChild(childUl);
      row.addEventListener('click', function () {
        toggleDir(row, childUl, entry.path);
      });
    } else {
      row.addEventListener('click', function () {
        openFile(entry, row);
      });
    }
    container.appendChild(li);
  }

  function toggleDir(row, childUl, path) {
    var open = row.classList.toggle('is-open');
    if (!open) { childUl.style.display = 'none'; return; }
    childUl.style.display = '';
    if (childUl.dataset.loaded) return;   // lazy: fetch children only once
    childUl.dataset.loaded = '1';
    var loading = document.createElement('li');
    loading.className = 'md-loading';
    loading.textContent = 'Loading\\u2026';
    childUl.appendChild(loading);
    api('/api/tree', path).then(function (data) {
      childUl.innerHTML = '';
      if (!data.entries.length) {
        var empty = document.createElement('li');
        empty.className = 'md-loading';
        empty.textContent = '(no markdown files)';
        childUl.appendChild(empty);
        return;
      }
      data.entries.forEach(function (e) { makeRow(e, childUl); });
    }).catch(function (err) {
      childUl.innerHTML = '';
      var e = document.createElement('li');
      e.className = 'md-error';
      e.textContent = 'Error: ' + err.message;
      childUl.appendChild(e);
      childUl.dataset.loaded = '';        // allow retry on next open
    });
  }

  function openFile(entry, row) {
    if (active.row) active.row.classList.remove('is-active');
    row.classList.add('is-active');
    active.row = row;
    docTitle.textContent = entry.name;
    content.innerHTML = '<p class="md-empty">Loading\\u2026</p>';
    saveStatus.textContent = '';
    api('/api/render', entry.path).then(function (data) {
      content.innerHTML = data.html;
      content.scrollTop = 0;
      document.title = data.title;
      active.source = entry.path;
      active.savePath = data.savePath;
      saveBtn.disabled = false;
      // Fragments swapped in via innerHTML carry no <script>; diagrams must
      // be rendered explicitly after each load.
      if (window.__md2htmlRenderMermaid) {
        window.__md2htmlRenderMermaid('#md-content .mermaid');
      }
    }).catch(function (err) {
      content.innerHTML = '<p class="md-error">Error: ' + err.message + '</p>';
      saveBtn.disabled = true;
    });
  }

  saveBtn.addEventListener('click', function () {
    if (!active.source) return;
    var def = active.savePath || '';
    var same = window.confirm(
      'Save to the same location as the Markdown file?\\n\\n' +
      'OK  = save here:\\n' + def + '\\n\\n' +
      'Cancel = choose a different location.'
    );
    var target = def;
    if (!same) {
      var chosen = window.prompt('Enter the full path to save the HTML file:', def);
      if (chosen === null) { saveStatus.textContent = 'Save cancelled.'; return; }
      target = chosen.trim();
      if (!target) { saveStatus.textContent = 'Save cancelled (empty path).'; return; }
    }
    saveBtn.disabled = true;
    saveStatus.textContent = 'Saving\\u2026';
    fetch('/api/save', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ source: active.source, path: target })
    }).then(function (r) {
      return r.json().then(function (data) { return { ok: r.ok, data: data }; });
    }).then(function (res) {
      if (res.ok && res.data.ok) saveStatus.textContent = 'Saved to ' + res.data.path;
      else saveStatus.textContent = 'Error: ' + (res.data.error || 'save failed');
    }).catch(function (err) {
      saveStatus.textContent = 'Error: ' + err.message;
    }).finally(function () { saveBtn.disabled = false; });
  });

  // Initial top-level load.
  api('/api/tree', '').then(function (data) {
    if (!data.entries.length) {
      tree.innerHTML = '<li class="md-loading">(no markdown files)</li>';
      return;
    }
    data.entries.forEach(function (e) { makeRow(e, tree); });
  }).catch(function (err) {
    tree.innerHTML = '<li class="md-error">Error: ' + err.message + '</li>';
  });
})();
"""


def build_shell(root_name: str, config: AppConfig) -> str:
    """Build the directory-mode app shell HTML document."""
    safe_root = html.escape(root_name)
    theme_toggle_btn = (
        '<button class="md-btn md-btn-ghost" data-theme-toggle '
        'title="Toggle light/dark theme">☀ Light</button>'
    )
    return (
        "<!DOCTYPE html>\n"
        '<html lang="en">\n'
        "<head>\n"
        '<meta charset="utf-8">\n'
        '<meta name="viewport" content="width=device-width, initial-scale=1">\n'
        f"<title>{safe_root}</title>\n"
        f"<style>{PAGE_CSS}{_SHELL_CSS}</style>\n"
        f"<script>{THEME_INIT_JS}</script>\n"
        "</head>\n"
        "<body>\n"
        '<div class="md-app">\n'
        '  <aside class="md-sidebar">\n'
        f'    <div class="md-sidebar-head" title="{safe_root}">{safe_root}</div>\n'
        '    <ul class="md-tree" id="md-tree"></ul>\n'
        "  </aside>\n"
        '  <div class="md-main">\n'
        '    <div class="md-toolbar">\n'
        '      <span class="md-title" id="md-doc-title">Select a file…</span>\n'
        '      <span class="md-spacer"></span>\n'
        '      <span class="md-status" id="md-save-status"></span>\n'
        f"      {theme_toggle_btn}\n"
        '      <button class="md-btn" id="md-save-btn" disabled>Save to HTML</button>\n'
        "    </div>\n"
        '    <main class="md-content" id="md-content">\n'
        '      <p class="md-empty">Pick a Markdown file from the tree to preview it here.</p>\n'
        "    </main>\n"
        "  </div>\n"
        "</div>\n"
        f"<script>{THEME_TOGGLE_JS}</script>\n"
        f"<script>{MERMAID_JS}</script>\n"
        f"<script>{MERMAID_INIT_JS}</script>\n"
        f"<script>{_TREE_JS}</script>\n"
        "</body>\n"
        "</html>\n"
    )
