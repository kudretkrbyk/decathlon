#!/usr/bin/env bash
set -euo pipefail

cd "$(dirname "$0")"

python3 prepare_category_csvs.py

python3 fetch_from_csv.py \
  gr-category-product-listing.cleaned.csv \
  --output-root data/batch \
  --manifest data/batch/gr-manifest.csv \
  --workers 4 \
  --skip-existing

python3 fetch_from_csv.py \
  tr-category-product-listing.cleaned.csv \
  --output-root data/batch \
  --manifest data/batch/tr-manifest.csv \
  --workers 1 \
  --skip-existing
