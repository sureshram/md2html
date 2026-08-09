"""md2html - Convert a Markdown file to HTML in memory and render it in the browser.

The package is intentionally small and modular:
  - config.py     : application configuration (no secrets here)
  - converter.py  : pure Markdown -> HTML conversion (in memory, no file output)
  - server.py     : local HTTP server that serves the cached HTML and saves on demand
  - cli.py        : command line entry point that wires everything together
"""

__version__ = "1.0.0"
