#!/usr/bin/env python3

import argparse
import csv
import json
import sys
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path
from typing import Iterable

from fetch_decathlon_listing import build_default_output_path, fetch_listing_payload


def read_urls(csv_path: Path) -> list[str]:
    with csv_path.open(encoding="utf-8-sig", newline="") as handle:
        reader = csv.DictReader(handle, delimiter=";")
        if not reader.fieldnames:
            raise ValueError(f"CSV basligi okunamadi: {csv_path}")

        url_field = "url" if "url" in reader.fieldnames else reader.fieldnames[0]
        urls = []
        seen = set()
        for row in reader:
            url = (row.get(url_field) or "").strip()
            if not url or url in seen:
                continue
            seen.add(url)
            urls.append(url)
        return urls


def save_payload(payload: dict, output_root: Path | None = None) -> Path:
    output_path = build_default_output_path(payload["source"]["category_url"])
    if output_root:
        site_dir = Path(payload["source"]["site"])
        output_path = output_root / site_dir / output_path.name

    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    return output_path


def resolve_output_path(url: str, output_root: Path | None = None) -> Path:
    output_path = build_default_output_path(url)
    if output_root:
        site_dir = output_path.parent.name
        output_path = output_root / site_dir / output_path.name
    return output_path


def fetch_one(url: str, output_root: Path | None = None, skip_existing: bool = False) -> dict:
    output_path = resolve_output_path(url, output_root=output_root)
    if skip_existing and output_path.exists():
        payload = json.loads(output_path.read_text(encoding="utf-8"))
        return {
            "url": url,
            "status": "ok",
            "product_count": len(payload.get("products", [])),
            "output_path": str(output_path),
            "site": payload.get("source", {}).get("site", ""),
        }

    payload = fetch_listing_payload(url)
    output_path = save_payload(payload, output_root=output_root)
    return {
        "url": url,
        "status": "ok",
        "product_count": len(payload["products"]),
        "output_path": str(output_path),
        "site": payload["source"]["site"],
    }


def write_manifest(manifest_path: Path, rows: Iterable[dict]) -> None:
    manifest_path.parent.mkdir(parents=True, exist_ok=True)
    rows = list(rows)
    fieldnames = ["status", "site", "url", "product_count", "output_path", "error"]
    with manifest_path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fieldnames, delimiter=";")
        writer.writeheader()
        for row in rows:
            writer.writerow(row)


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="CSV icindeki kategori URL'lerini toplu olarak ceker.")
    parser.add_argument("csv_files", nargs="+", help="Islenecek CSV dosyalari")
    parser.add_argument("--output-root", default="data/batch", help="Cikti kok klasoru")
    parser.add_argument("--manifest", default="data/batch/manifest.csv", help="Ozet manifest yolu")
    parser.add_argument("--workers", type=int, default=4, help="Paralel isci sayisi")
    parser.add_argument("--skip-existing", action="store_true", help="Var olan JSON dosyalarini tekrar cekme")
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    csv_paths = [Path(path) for path in args.csv_files]
    output_root = Path(args.output_root)
    manifest_path = Path(args.manifest)

    urls = []
    for csv_path in csv_paths:
        urls.extend(read_urls(csv_path))

    results = []
    errors = 0
    with ThreadPoolExecutor(max_workers=max(1, args.workers)) as executor:
        future_map = {
            executor.submit(fetch_one, url, output_root, args.skip_existing): url for url in urls
        }
        for future in as_completed(future_map):
            url = future_map[future]
            try:
                result = future.result()
                results.append(result)
                print(f"OK  {result['product_count']:>4}  {url}")
            except Exception as exc:  # noqa: BLE001
                errors += 1
                result = {
                    "url": url,
                    "status": "error",
                    "product_count": "",
                    "output_path": "",
                    "site": "",
                    "error": str(exc),
                }
                results.append(result)
                print(f"ERR       {url} -> {exc}", file=sys.stderr)

    results.sort(key=lambda row: (row["status"], row["url"]))
    write_manifest(manifest_path, results)
    print(f"Toplam URL: {len(urls)} | Basarili: {len(urls) - errors} | Hatali: {errors}")
    print(f"Manifest: {manifest_path}")
    return 1 if errors else 0


if __name__ == "__main__":
    raise SystemExit(main())
