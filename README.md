# md2html

A small CLI that converts Markdown to HTML **in memory** and renders it in your
browser. Point it at a single file for a one-page preview, or at a **directory**
to browse a tree of Markdown files. No HTML file is written to disk unless you
click the **Save to HTML** button.

## Features

- **File or directory mode** — pass a `.md` file for a single preview, or a
  directory (e.g. `md2html .`) to get a **tree navigator**: click any Markdown
  file in the sidebar to render it in the content pane.
- **Lazy tree loading** — directory levels are listed (via `os.scandir`) only
  when you expand them, so it stays fast even on large trees.
- **In-memory conversion** — Markdown is converted on demand and cached in RAM;
  nothing touches disk during preview.
- **Browser preview** — a local HTTP server serves the HTML and your default
  browser opens automatically.
- **Save to HTML button** — saves the rendered page. It first asks whether to
  save next to the original Markdown file (default) or to a different location.
- **GitHub-flavoured styling** — tables, fenced code with syntax highlighting,
  blockquotes, admonitions.
- **Black / light theme toggle** — defaults to a true-black dark theme. A toggle
  in the preview toolbar switches to light mode; the choice is remembered (localStorage).
  The saved file carries its own small floating toggle so it stays switchable.
- **Self-contained output** — the saved `.html` embeds its own CSS (no external
  assets) and does not include the preview toolbar.

## Requirements

- Python 3.8+
- Dependencies are installed automatically into a local virtual environment on
  first run (see `requirements.txt`).

## Usage

```bash
./run.sh path/to/file.md     # single-file preview
./run.sh path/to/docs/       # browse a directory tree
./run.sh .                   # browse the current directory
```

The first run creates `.venv/` and installs dependencies; later runs reuse it.

### Directory (tree navigator) mode

When the argument is a directory, the page shows a sidebar tree of folders and
Markdown files. The tree is loaded **lazily** — each folder fetches its children
only the first time you expand it. Clicking a file renders its HTML into the
content pane (single-page; the page is not reloaded). Dotfiles and noise
directories (`.git`, `.venv`, `node_modules`, `__pycache__`, …) are hidden, and
only Markdown files (`.md`, `.markdown`, `.mdown`, `.mkd`) are listed. The
visible/ignored sets live in `md2html/config.py`.

### Options

| Option           | Description                                              |
|------------------|----------------------------------------------------------|
| `--port N`       | Bind the preview server to port N (default: a free port).|
| `--host HOST`    | Bind address (default: `127.0.0.1`).                     |
| `--no-browser`   | Don't open the browser; just print the URL.             |
| `-v`, `--verbose`| Enable debug logging.                                   |
| `--version`      | Print the version.                                      |

Stop the server with `Ctrl+C`.

### Running without the launcher

```bash
python -m md2html path/to/file.md
```

## How "Save to HTML" works

1. Click **Save to HTML** in the toolbar (in directory mode it saves the file
   currently shown in the content pane).
2. A dialog asks: *save to the same location as the Markdown file?*
   - **OK** → saves as `<same-folder>/<same-name>.html`.
   - **Cancel** → a second prompt lets you type any full path.
3. The server re-renders the clean (toolbar-free) HTML and reports the saved path.

## Add to your PATH

So you can run `md2html file.md` from anywhere, symlink `run.sh` into a directory
that is already on your `PATH` (e.g. `~/.local/bin` or `/usr/local/bin`):

```bash
# Option A — ~/.local/bin (no sudo; ensure it is on your PATH)
mkdir -p ~/.local/bin
ln -sf "$(pwd)/run.sh" ~/.local/bin/md2html

# Option B — /usr/local/bin (may require sudo)
sudo ln -sf "$(pwd)/run.sh" /usr/local/bin/md2html
```

If `~/.local/bin` is not yet on your PATH, add this to `~/.zshrc` and restart the shell:

```bash
echo 'export PATH="$HOME/.local/bin:$PATH"' >> ~/.zshrc
```

Then, from anywhere:

```bash
md2html notes.md
```

## Project layout

```
markdown-to-html/
├── md2html/
│   ├── __init__.py
│   ├── __main__.py     # enables `python -m md2html`
│   ├── cli.py          # argument parsing + orchestration (file vs directory)
│   ├── config.py       # application configuration
│   ├── converter.py    # Markdown -> HTML (in memory, no file output)
│   ├── filetree.py     # fast, lazy directory listing (scandir + path guard)
│   ├── services.py     # AppService: orchestrates convert/list/save (API logic)
│   ├── browser.py      # directory-mode app shell (sidebar tree + content pane)
│   └── server.py       # thin HTTP/API layer over AppService
├── tests/
│   └── test_filetree.py
├── requirements.txt
├── run.sh              # launcher (creates venv, installs deps, runs CLI)
└── README.md
```

### Architecture

The pieces are decoupled so each can evolve independently:

| Layer | File | Responsibility |
|-------|------|----------------|
| Markdown → HTML | `converter.py` | Pure, in-memory conversion |
| Directory listing | `filetree.py` | Lazy `os.scandir` listing + path-traversal guard |
| Application service | `services.py` | Orchestrates conversion, listing, saving |
| Frontend shell | `browser.py` | Tree navigator UI (HTML/CSS/JS) |
| HTTP/API | `server.py` | Routes requests to the service |

API endpoints (directory mode): `GET /api/tree?path=`, `GET /api/render?path=`,
`POST /api/save`.

## Tests

```bash
python -m unittest discover -s tests
```

`tests/test_filetree.py` covers the directory listing and the security-critical
path-traversal guard (rejects `../` escapes, absolute paths, and symlink
escapes).
