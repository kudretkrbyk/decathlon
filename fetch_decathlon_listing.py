#!/usr/bin/env python3

import argparse
import json
import re
import sys
import time
import unicodedata
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import parse_qs, quote, urlparse
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen


DEFAULT_URL = "https://www.decathlon.com.gr/el/12556-skenes-kampin-nk"

USER_AGENT = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
    "AppleWebKit/537.36 (KHTML, like Gecko) "
    "Chrome/135.0.0.0 Safari/537.36"
)

RETRYABLE_HTTP_CODES = {429, 500, 502, 503, 504}


def read_url_with_retries(request: Request, timeout: int, attempts: int = 5) -> str:
    last_error = None
    for attempt in range(1, attempts + 1):
        try:
            with urlopen(request, timeout=timeout) as response:
                charset = response.headers.get_content_charset() or "utf-8"
                return response.read().decode(charset, errors="replace")
        except HTTPError as exc:
            last_error = exc
            if exc.code not in RETRYABLE_HTTP_CODES or attempt == attempts:
                raise
        except URLError as exc:
            last_error = exc
            if attempt == attempts:
                raise

        time.sleep(min(2 ** attempt, 30))

    raise last_error


def fetch_html(url: str) -> str:
    request = Request(
        url,
        headers={
            "User-Agent": USER_AGENT,
            "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
            "Accept-Language": "el-GR,el;q=0.9,en;q=0.8",
        },
    )

    return read_url_with_retries(request, timeout=30)


def fetch_markdown_mirror(url: str) -> str:
    mirror_url = f"https://r.jina.ai/http://{quote(url, safe=':/?&=%')}"
    request = Request(
        mirror_url,
        headers={
            "User-Agent": USER_AGENT,
            "Accept": "text/plain,text/markdown;q=0.9,*/*;q=0.8",
        },
    )

    return read_url_with_retries(request, timeout=60)


def parse_site_code(url: str) -> str:
    hostname = urlparse(url).netloc.lower()
    if hostname.endswith("decathlon.com.gr"):
        return "decathlon_gr"
    if hostname.endswith("decathlon.com.tr"):
        return "decathlon_tr"
    return hostname.replace(".", "_")


def slugify(value: str) -> str:
    normalized = unicodedata.normalize("NFKD", value)
    ascii_value = normalized.encode("ascii", "ignore").decode("ascii")
    slug = re.sub(r"[^a-zA-Z0-9]+", "-", ascii_value).strip("-").lower()
    return slug or "listing"


def parse_category_slug(url: str) -> str:
    path_parts = [part for part in urlparse(url).path.split("/") if part]
    return slugify(path_parts[-1] if path_parts else "listing")


def build_default_output_path(url: str) -> Path:
    parsed = urlparse(url)
    path_parts = [slugify(part) for part in parsed.path.split("/") if part]
    site_dir = Path("data") / parse_site_code(url)
    file_stem = "__".join(path_parts) if path_parts else "listing"
    return site_dir / f"{file_stem}.json"


def extract_prestashop_data(html: str) -> dict:
    match = re.search(r"prestashop=(\{.*?\}),refreshProductMetaUrl=", html, re.DOTALL)
    if not match:
        raise ValueError("HTML icinde prestashop objesi bulunamadi.")

    return json.loads(match.group(1))


def clean_product(product: dict) -> dict:
    return {
        "model_code": product.get("id_code_model"),
        "super_model_id": product.get("id_super_model"),
        "article_code": product.get("id_code_article"),
        "product_id": product.get("id_product"),
        "product_attribute_id": product.get("id_product_attribute"),
        "sku": product.get("sku"),
        "sku_group_id": product.get("sku_group_id"),
        "name": product.get("product_name"),
        "brand": product.get("brand"),
        "category": product.get("nature"),
        "price": product.get("prix"),
        "regular_price": product.get("regular"),
        "currency": product.get("currency"),
        "currency_sign": product.get("currency_sign"),
        "percent_off": product.get("percentoff"),
        "rating_average": product.get("rating_average"),
        "rating_count": product.get("rating_count"),
        "available": bool(product.get("available")),
        "stock": product.get("stock"),
        "country_available": product.get("country_available"),
        "zone_available": product.get("zone_available"),
        "fulfillment_types": product.get("fulfillment_types"),
        "color": product.get("generic_color"),
        "size": product.get("size"),
        "url": product.get("url"),
        "image_url": product.get("image_url"),
        "thumb_url": product.get("thumb_url"),
        "last_updated_on": product.get("last_updated_on"),
        "lowest_price_in_30_days": product.get("lowest_price_in_30_days"),
    }


def build_output_from_prestashop(url: str, prestashop_data: dict) -> dict:
    algolia = prestashop_data["modules"]["oneshop_algolia"]
    products = [clean_product(product) for product in algolia["resultHits"]]

    return {
        "source": {
            "site": parse_site_code(url),
            "category_url": url,
            "fetched_at_utc": datetime.now(timezone.utc).isoformat(),
            "fetch_mode": "embedded_prestashop_json",
        },
        "category": {
            "slug": parse_category_slug(url),
            "query": algolia.get("query"),
            "controller": algolia.get("controller"),
            "product_count": len(products),
        },
        "products": products,
    }


def parse_tr_markdown_products(markdown: str) -> list[dict]:
    start = markdown.find("\n[")
    if start == -1:
        raise ValueError("TR markdown icerisinde urun baslangici bulunamadi.")

    footer_markers = [
        "\n[Mobil Uygulamamız]",
        "\nBizi Takip Edin",
    ]
    end = -1
    for marker in footer_markers:
        marker_index = markdown.find(marker, start)
        if marker_index != -1:
            end = marker_index
            break
    if end == -1:
        end = len(markdown)

    body = markdown[start:end]
    blocks = [
        block.strip()
        for block in re.split(r"Sepete Ekle|Mağaza Stoğunu Kontrol Et", body)
        if "[**" in block
    ]
    products = []

    for block in blocks:
        first_link = re.search(
            r"\[(?P<title>[^\]]+)\]\((?P<url>https://www\.decathlon\.com\.tr/p/[^\)]+)\)",
            block,
        )
        brand_line = re.search(
            r"\[\*\*(?P<brand>[^*]+)\*\* ## (?P<name>[^\]]+)\]"
            r"\((?P<base_url>https://www\.decathlon\.com\.tr/p/[^\)]+)\)"
            r"(?:\[\((?P<rating_count>\d+)\)\]\([^\)]*\))?",
            block,
        )
        if not first_link or not brand_line:
            continue

        product_url = first_link.group("url")
        parsed_url = urlparse(product_url)
        query = parse_qs(parsed_url.query)
        image_match = re.search(r"!\[[^\]]*\]\((https://[^)\s]+)\)", block)
        prices = re.findall(r"₺\s*([0-9.]+)", block)
        percent_off_match = re.search(r"-(\d+)%", block)
        discount_dates_match = re.search(
            r"\*(\d{2}\.\d{2}\.\d{4}\s*-\s*\d{2}\.\d{2}\.\d{4}\s*arası)",
            block,
        )

        current_price = float(prices[0].replace(".", "")) if prices else None
        regular_price = float(prices[1].replace(".", "")) if len(prices) > 1 else current_price

        products.append(
            {
                "model_code": query.get("mc", [None])[0],
                "super_model_id": re.search(r"R-p-(\d+)", product_url).group(1)
                if re.search(r"R-p-(\d+)", product_url)
                else None,
                "article_code": None,
                "product_id": int(re.search(r"R-p-(\d+)", product_url).group(1))
                if re.search(r"R-p-(\d+)", product_url)
                else None,
                "product_attribute_id": None,
                "sku": None,
                "sku_group_id": query.get("mc", [None])[0],
                "name": brand_line.group("name").strip(),
                "brand": brand_line.group("brand").strip(),
                "category": None,
                "price": current_price,
                "regular_price": regular_price,
                "currency": "TRY",
                "currency_sign": "₺",
                "percent_off": int(percent_off_match.group(1)) if percent_off_match else 0,
                "rating_average": None,
                "rating_count": int(brand_line.group("rating_count"))
                if brand_line.group("rating_count")
                else None,
                "available": True,
                "stock": None,
                "country_available": True,
                "zone_available": None,
                "fulfillment_types": None,
                "color": query.get("c", [None])[0],
                "size": None,
                "url": product_url,
                "base_product_url": brand_line.group("base_url"),
                "image_url": image_match.group(1) if image_match else None,
                "thumb_url": None,
                "last_updated_on": None,
                "lowest_price_in_30_days": None,
                "discount_period": discount_dates_match.group(1) if discount_dates_match else None,
                "raw_title": first_link.group("title").strip(),
            }
        )

    if not products:
        raise ValueError("TR markdown icinden urun listesi ayrisamadi.")

    return products


def extract_tr_total_products(markdown: str) -> int | None:
    match = re.search(r"\n(\d+)\s+Ürünler", markdown)
    return int(match.group(1)) if match else None


def build_tr_page_url(url: str, offset: int, size: int) -> str:
    if offset == 0:
        return url

    separator = "&" if urlparse(url).query else "?"
    return f"{url}{separator}from={offset}&size={size}"


def build_output_from_tr_markdown(url: str) -> dict:
    page_size = 40
    first_page_markdown = fetch_markdown_mirror(url)
    total_products = extract_tr_total_products(first_page_markdown)
    all_products = parse_tr_markdown_products(first_page_markdown)
    page_urls = [build_tr_page_url(url, 0, page_size)]

    if total_products:
        for offset in range(page_size, total_products, page_size):
            page_url = build_tr_page_url(url, offset, page_size)
            page_urls.append(page_url)
            page_markdown = fetch_markdown_mirror(page_url)
            all_products.extend(parse_tr_markdown_products(page_markdown))

    deduped_products = []
    seen_keys = set()
    for product in all_products:
        key = product.get("model_code") or product.get("url")
        if key in seen_keys:
            continue
        seen_keys.add(key)
        deduped_products.append(product)

    title_match = re.search(r"^Title:\s*(.+)$", first_page_markdown, re.MULTILINE)

    return {
        "source": {
            "site": parse_site_code(url),
            "category_url": url,
            "fetched_at_utc": datetime.now(timezone.utc).isoformat(),
            "fetch_mode": "markdown_mirror",
            "page_urls": page_urls,
        },
        "category": {
            "slug": parse_category_slug(url),
            "title": title_match.group(1).strip() if title_match else None,
            "controller": "category",
            "product_count": len(deduped_products),
            "reported_product_count": total_products,
        },
        "products": deduped_products,
    }


def fetch_listing_payload(url: str) -> dict:
    if parse_site_code(url) == "decathlon_tr":
        return build_output_from_tr_markdown(url)

    html = fetch_html(url)
    prestashop_data = extract_prestashop_data(html)
    return build_output_from_prestashop(url, prestashop_data)


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Decathlon kategori sayfasindan urun listesini cekip JSON olarak kaydeder."
    )
    parser.add_argument("--url", default=DEFAULT_URL, help="Cekilecek kategori URL'si")
    parser.add_argument(
        "--output",
        default=None,
        help="JSON dosyasinin kaydedilecegi yol",
    )
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    output_path = Path(args.output) if args.output else build_default_output_path(args.url)

    try:
        payload = fetch_listing_payload(args.url)
    except HTTPError as exc:
        print(f"HTTP hatasi: {exc.code} {exc.reason}", file=sys.stderr)
        return 1
    except URLError as exc:
        print(f"Baglanti hatasi: {exc.reason}", file=sys.stderr)
        return 1
    except (KeyError, ValueError, json.JSONDecodeError) as exc:
        print(f"Veri ayrisma hatasi: {exc}", file=sys.stderr)
        return 1

    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")

    print(f"{len(payload['products'])} urun kaydedildi: {output_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
