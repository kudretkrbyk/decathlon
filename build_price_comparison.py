#!/usr/bin/env python3

import json
from collections import defaultdict
from datetime import datetime, timezone
from pathlib import Path


EUR_TRY_RATE = 52.0707
EUR_TRY_RATE_DATE = "2026-04-08"
EUR_TRY_RATE_SOURCE = (
    "https://www.ecb.europa.eu/stats/policy_and_exchange_rates/"
    "euro_reference_exchange_rates/html/index.en.html"
)

GR_DIR = Path("data/batch/decathlon_gr")
TR_DIR = Path("data/batch/decathlon_tr")
OUTPUT_PATH = Path("data/price-comparison/gr_tr_price_comparison.json")


def aggregate_country(country_dir: Path, country_code: str) -> dict:
    aggregated = {}

    for json_path in sorted(country_dir.glob("*.json")):
        payload = json.loads(json_path.read_text(encoding="utf-8"))
        listing_url = payload["source"]["category_url"]
        category_slug = payload.get("category", {}).get("slug")

        for product in payload["products"]:
            model_code = product.get("model_code")
            if not model_code:
                continue

            record = aggregated.setdefault(
                model_code,
                {
                    "model_code": model_code,
                    "brand": product.get("brand"),
                    "image_url": product.get("image_url"),
                    "currency": product.get("currency"),
                    "entries_count": 0,
                    "product_urls": set(),
                    "category_urls": set(),
                    "category_slugs": set(),
                    "prices": [],
                    "best_offer": None,
                    "names": defaultdict(int),
                },
            )

            record["entries_count"] += 1
            record["brand"] = record["brand"] or product.get("brand")
            record["image_url"] = record["image_url"] or product.get("image_url")
            record["currency"] = record["currency"] or product.get("currency")
            record["product_urls"].add(product.get("url"))
            record["category_urls"].add(listing_url)
            if category_slug:
                record["category_slugs"].add(category_slug)

            if product.get("name"):
                record["names"][product["name"]] += 1

            price = product.get("price")
            if price is not None:
                record["prices"].append(price)
                if record["best_offer"] is None or price < record["best_offer"]["price"]:
                    record["best_offer"] = {
                        "price": price,
                        "regular_price": product.get("regular_price"),
                        "product_url": product.get("url"),
                        "listing_url": listing_url,
                        "available": product.get("available"),
                    }

    normalized = {}
    for model_code, record in aggregated.items():
        best_name = None
        if record["names"]:
            best_name = max(record["names"].items(), key=lambda item: item[1])[0]

        normalized[model_code] = {
            "model_code": model_code,
            "country": country_code,
            "name": best_name,
            "brand": record["brand"],
            "image_url": record["image_url"],
            "currency": record["currency"],
            "entries_count": record["entries_count"],
            "best_price": record["best_offer"]["price"] if record["best_offer"] else None,
            "best_regular_price": (
                record["best_offer"]["regular_price"] if record["best_offer"] else None
            ),
            "best_product_url": (
                record["best_offer"]["product_url"] if record["best_offer"] else None
            ),
            "best_listing_url": (
                record["best_offer"]["listing_url"] if record["best_offer"] else None
            ),
            "available": record["best_offer"]["available"] if record["best_offer"] else None,
            "product_urls": sorted(url for url in record["product_urls"] if url),
            "category_urls": sorted(url for url in record["category_urls"] if url),
            "category_slugs": sorted(record["category_slugs"]),
        }

    return normalized


def build_comparison(gr_products: dict, tr_products: dict) -> dict:
    common_codes = sorted(set(gr_products) & set(tr_products))
    matches = []

    for model_code in common_codes:
        gr = gr_products[model_code]
        tr = tr_products[model_code]
        gr_price_try = round(gr["best_price"] * EUR_TRY_RATE, 2)
        tr_price_try = round(tr["best_price"], 2)

        if gr_price_try < tr_price_try:
            cheaper_country = "gr"
            expensive_try = tr_price_try
            cheap_try = gr_price_try
        elif tr_price_try < gr_price_try:
            cheaper_country = "tr"
            expensive_try = gr_price_try
            cheap_try = tr_price_try
        else:
            cheaper_country = "equal"
            expensive_try = gr_price_try
            cheap_try = tr_price_try

        savings_amount_try = round(expensive_try - cheap_try, 2)
        savings_percent = round((savings_amount_try / expensive_try) * 100, 2) if expensive_try else 0

        matches.append(
            {
                "model_code": model_code,
                "brand": tr.get("brand") or gr.get("brand"),
                "image_url": tr.get("image_url") or gr.get("image_url"),
                "gr": gr,
                "tr": tr,
                "comparison": {
                    "exchange_rate_eur_try": EUR_TRY_RATE,
                    "gr_price_try": gr_price_try,
                    "tr_price_try": tr_price_try,
                    "cheaper_country": cheaper_country,
                    "savings_amount_try": savings_amount_try,
                    "savings_percent": savings_percent,
                },
            }
        )

    matches.sort(
        key=lambda item: (
            item["comparison"]["cheaper_country"] == "equal",
            -item["comparison"]["savings_percent"],
            item["model_code"],
        )
    )

    return {
        "metadata": {
            "generated_at_utc": datetime.now(timezone.utc).isoformat(),
            "matched_product_count": len(matches),
            "gr_unique_product_count": len(gr_products),
            "tr_unique_product_count": len(tr_products),
            "exchange_rate": {
                "base_currency": "EUR",
                "quote_currency": "TRY",
                "rate": EUR_TRY_RATE,
                "date": EUR_TRY_RATE_DATE,
                "source": EUR_TRY_RATE_SOURCE,
            },
        },
        "matches": matches,
    }


def main() -> int:
    gr_products = aggregate_country(GR_DIR, "gr")
    tr_products = aggregate_country(TR_DIR, "tr")
    comparison = build_comparison(gr_products, tr_products)

    OUTPUT_PATH.parent.mkdir(parents=True, exist_ok=True)
    OUTPUT_PATH.write_text(
        json.dumps(comparison, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )

    print(
        f"Matched {comparison['metadata']['matched_product_count']} products -> {OUTPUT_PATH}"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
