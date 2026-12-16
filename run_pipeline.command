#!/bin/bash
# AIGov TextLab: one-click pipeline for macOS.
# Double-click in Finder, or run:  bash run_pipeline.command
# Steps: install/update -> scrape -> convert -> report -> data store. Safe to rerun:
# files already downloaded are skipped.

set -e
cd "$(dirname "$0")"
# identifies the scraper to the websites it visits; override with: export AIGOV_CONTACT=...
CONTACT="${AIGOV_CONTACT:-https://github.com/SYCaoC/aigov-textlab}"

echo "== 1/5 Python environment"
# The virtual environment lives in .venv.nosync: iCloud Drive does not sync folders whose
# name ends in .nosync. Syncing a venv creates "file 2" duplicates and can break imports.
VENV=".venv.nosync"
if [ ! -x "$VENV/bin/python" ]; then python3 -m venv "$VENV"; fi
source "$VENV/bin/activate"
export PYTHONPATH="$PWD/src${PYTHONPATH:+:$PYTHONPATH}"
pip install -q -e ".[dev,convert,excel,analysis,book]"
python -m aigov --version

echo
echo "== 2/5 Collect documents (raw/)"
python -m aigov scrape run -o raw/ --contact "$CONTACT" || echo "!! scrape finished with errors, see raw/scrape_log.csv"

echo
echo "== 3/5 Convert to Markdown (corpus/)"
python -m aigov convert raw/ corpus/ --metadata raw/manifest.csv

echo
echo "== 4/5 Descriptive report (report/)"
python -m aigov report corpus/ -o report/

echo
echo "== 5/5 Data store with checks (data/aigov.duckdb)"
python -m aigov warehouse corpus -o data --manifest raw/manifest.csv || echo "!! some checks failed, see the list above"

echo
echo "== Files to check"
echo "  raw/scrape_log.csv            failed downloads (status = error)"
echo "  raw/manual_downloads.csv      save these by hand into raw/<save_as>, then rerun"
echo "  corpus/conversion_report.csv  files with a flag"
echo "  report/report.md              summary; figures in report/figures/"
open report/report.md 2>/dev/null || true
open report/figures 2>/dev/null || true
echo
echo "Done. Next: double-click build_book.command to build the Jupyter Book and the report draft."
