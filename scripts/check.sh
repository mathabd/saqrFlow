#!/bin/bash
# Every check of this repository, on your machine or on GitHub: scripts/check.sh
# Needs python3 (3.11+), git, node and shellcheck. Docker is optional: it adds the search for leaked secrets.
set -euo pipefail
cd "$(dirname "$0")/.."
echo "== Scripts"; shellcheck -S warning scripts/*.sh
echo "== Python"
# An invalid escape sequence (SyntaxWarning) fails the check.
python3 -W error::SyntaxWarning -c "import ast,glob,pathlib;[ast.parse(pathlib.Path(f).read_text(encoding='utf-8'), f) for d in ('saqrflow','tableau','tests') for f in glob.glob(d+'/*.py')]"
echo "== JavaScript"; for f in tableau/*.js; do node --check "$f"; done
echo "== Tests"; python3 -m unittest discover -s tests
echo "== Secrets"
if command -v docker >/dev/null && docker info >/dev/null 2>&1; then
  docker run --rm -v "$PWD:/d:ro" ghcr.io/gitleaks/gitleaks:v8.30.1 dir /d --no-banner --redact
else echo "skipped: Docker is not available"; fi
echo "All checks passed."
