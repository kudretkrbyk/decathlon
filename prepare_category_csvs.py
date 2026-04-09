#!/usr/bin/env python3

import csv
import re
from pathlib import Path
from urllib.parse import urlparse


INPUT_OUTPUT_MAP = {
    "tr-category-product-listing.csv": "tr-category-product-listing.cleaned.csv",
    "gr-sitemap-en.csv": "gr-category-product-listing.cleaned.csv",
}


def keep_tr_url(url: str) -> bool:
    parts = [part for part in urlparse(url).path.split("/") if part]
    if not parts:
        return False
    if parts[0] in {"servis", "deals", "help", "account", "landing"}:
        return False
    return True


def keep_gr_url(url: str) -> bool:
    return bool(re.fullmatch(r"https://www\.decathlon\.com\.gr/en/\d+-[^/?#]+", url))


def write_cleaned_csv(input_path: Path, output_path: Path) -> None:
    with input_path.open(encoding="utf-8-sig", newline="") as handle:
        rows = list(csv.DictReader(handle, delimiter=";"))

    cleaned_rows = []
    for row in rows:
        url = row["url"].strip()
        if input_path.name.startswith("tr-") and not keep_tr_url(url):
            continue
        if input_path.name.startswith("gr-") and not keep_gr_url(url):
            continue
        cleaned_rows.append({"url": url})

    output_path.parent.mkdir(parents=True, exist_ok=True)
    with output_path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=["url"], delimiter=";")
        writer.writeheader()
        writer.writerows(cleaned_rows)

    print(f"{input_path.name}: {len(cleaned_rows)} URL -> {output_path.name}")


def main() -> int:
    for input_name, output_name in INPUT_OUTPUT_MAP.items():
        write_cleaned_csv(Path(input_name), Path(output_name))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
