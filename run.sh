#!/usr/bin/env bash
#
# run.sh - Launcher for the md2html tool.
#
# Responsibilities:
#   * Resolve its own location so it works no matter where it is called from
#     (including when symlinked onto the PATH).
#   * Create a local virtual environment and install dependencies on first run.
#   * Forward all command line arguments to the md2html CLI.
#
# Usage:
#   ./run.sh path/to/file.md [--port 8000] [--no-browser] [--verbose]
#
set -euo pipefail

# --- Resolve the real directory of this script (follow symlinks) ---
SOURCE="${BASH_SOURCE[0]}"
while [ -h "$SOURCE" ]; do
  DIR="$(cd -P "$(dirname "$SOURCE")" >/dev/null 2>&1 && pwd)"
  SOURCE="$(readlink "$SOURCE")"
  [[ "$SOURCE" != /* ]] && SOURCE="$DIR/$SOURCE"
done
PROJECT_DIR="$(cd -P "$(dirname "$SOURCE")" >/dev/null 2>&1 && pwd)"

VENV_DIR="$PROJECT_DIR/.venv"
PYTHON_BIN="${PYTHON_BIN:-python3}"

# --- Create the virtual environment on first run ---
if [ ! -d "$VENV_DIR" ]; then
  echo "[md2html] Creating virtual environment in $VENV_DIR" >&2
  "$PYTHON_BIN" -m venv "$VENV_DIR"
  # shellcheck disable=SC1091
  source "$VENV_DIR/bin/activate"
  echo "[md2html] Installing dependencies..." >&2
  pip install --quiet --upgrade pip
  pip install --quiet -r "$PROJECT_DIR/requirements.txt"
else
  # shellcheck disable=SC1091
  source "$VENV_DIR/bin/activate"
fi

# --- Run the CLI without changing the caller's working directory ---
# PYTHONPATH makes the md2html package importable from anywhere, while staying
# in the user's current directory so relative file paths resolve correctly.
export PYTHONPATH="$PROJECT_DIR${PYTHONPATH:+:$PYTHONPATH}"
exec python -m md2html "$@"
