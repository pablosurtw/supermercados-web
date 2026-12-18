"""
Unified Scraper & JSON Database Builder for SuperPrecios.

Replaces the 200+ individual category scripts and process_data.py with a single
configurable engine driven by scrapers_config.json.

Outputs:
  - Optimized WebP images directly in images/<market>/<slug>.webp
  - Per-target JSON files in datos_json/<market>/<target_id>.json
  - Per-market JSON files in datos_json/<market>.json
  - Master database products.json (preserving price history)
  - Split web payloads in data/meta.json and data/categories/<category>.json
"""

from __future__ import annotations

import argparse
import datetime
import glob
import io
import json
import os
import random
import re
import sys
import time
import unicodedata
from pathlib import Path
from typing import Any

import requests
from PIL import Image

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")

FALLBACK_IMAGE = (
    "https://images.unsplash.com/photo-1542838132-92c53300491e?auto=format&fit=crop&w=400&q=80"
)

# Selector profiles for VTEX / Magento stores
PLATFORM_PROFILES: dict[str, dict[str, Any]] = {
    "vtex_carrefour": {
        "cookie_selector": "#onetrust-accept-btn-handler",
        "card_selectors": [
            '[class*="product-summary-status"]',
            '[class*="galleryItem"]',
            '[class*="product-summary"]',
            'section[class*="container"]',
        ],
        "title_selectors": [
            '[class*="productBrand"]',
            '[class*="brandName"]',
            '[class*="productName"]',
            "h2",
            "h3",
        ],
        "price_selectors": [
            '[class*="valtech-carrefourar-product-price-0-x-currencyContainer"]',
            '[class*="valtech-carrefourar-product-price-0-x-sellingPriceValue"]',
            '[class*="valtech-carrefourar-product-price-0-x-sellingPrice"]',
            '[class*="valtech-carrefourar-product-price-0-x"]',
        ],
        "join_price_children": True,
        "referer": "https://www.carrefour.com.ar/",
    },
    "vtex_changomas": {
        "cookie_selector": None,
        "card_selectors": [
            '[class*="galleryItem"]',
            '[class*="product-summary"]',
            'article[class*="product"]',
        ],
        "title_selectors": [
            '[class*="productBrand"]',
            '[class*="brandName"]',
            '[class*="productName"]',
            '[class*="product-name"]',
            "h2",
            "h3",
        ],
        "price_selectors": [
            '[class*="valtech-gdn-dynamic-product-1-x-currencyContainer"]',
            '[class*="valtech-gdn-dynamic-product-1-x-dynamicProductPrice"]',
            '[class*="valtech-gdn-dynamic-product-1-x-weighablePriceWrapper"]',
            '[class*="valtech-gdn-dynamic-product-1-x"]',
        ],
        "join_price_children": True,
        "referer": "https://www.masonline.com.ar/",
    },
    "vtex_vea": {
        "cookie_selector": None,
        "card_selectors": [
            '[class*="galleryItem"]',
            '[class*="product-summary"]',
            'article[class*="product"]',
        ],
        "title_selectors": [
            '[class*="nameContainer"]',
            '[class*="productBrand"]',
            '[class*="brandName"]',
            '[class*="productName"]',
            "h2",
            "h3",
        ],
        "price_selectors": [
            "#priceContainer",
            '[class*="priceContainer"]',
            '[class*="veaargentina-store-theme"]',
            '[id*="price"]',
            '[class*="Price"]',
        ],
        "join_price_children": False,
        "referer": "https://www.vea.com.ar/",
    },
    "magento_maxiconsumo": {
        "cookie_selector": None,
        "card_selectors": [
            "li.product-item",
            '[class*="product-item"]',
        ],
        "title_selectors": [
            "a.product-item-link",
            '[class*="product-item-link"]',
            '[class*="product-name"]',
        ],
        "price_selectors": ["span.price"],
        "join_price_children": True,
        "referer": "https://maxiconsumo.com/",
    },
}


def log(msg: str) -> None:
    hora = datetime.datetime.now().strftime("%H:%M:%S")
    print(f"[{hora}] {msg}")


def slugify(text: str, max_len: int = 60) -> str:
    """Converts a product name into a clean, ASCII-safe filename slug."""
    norm = unicodedata.normalize("NFKD", text or "").encode("ascii", "ignore").decode("ascii")
    norm = re.sub(r"[^a-zA-Z0-9]+", "_", norm.lower()).strip("_")
    return (norm[:max_len].strip("_")) or "producto"


def parse_price(raw_value: Any) -> float:
    """Parses Argentine formatted prices (e.g. '$ 1.234,56') or numeric values into float."""
    if raw_value is None:
        return 0.0
    if isinstance(raw_value, (int, float)):
        val = float(raw_value)
        return val if val > 0 and val != float("inf") else 0.0

    texto = str(raw_value).strip()
    limpio = re.sub(r"[^\d,.]", "", texto)
    if not limpio:
        return 0.0

    # Handle Argentine format (dot as thousands, comma as decimal) vs US float
    if "," in limpio:
        limpio = limpio.replace(".", "").replace(",", ".")
    elif limpio.count(".") > 1:
        limpio = limpio.replace(".", "")
    elif "." in limpio:
        parts = limpio.split(".")
        if len(parts[-1]) == 3:
            limpio = limpio.replace(".", "")

    try:
        val = float(limpio)
        return val if val > 0 and val != float("inf") else 0.0
    except ValueError:
        return 0.0


def format_price_display(price: float) -> str:
    if price <= 0:
        return "No disponible"
    entero, dec = f"{price:.2f}".split(".")
    entero_fmt = f"{int(entero):,}".replace(",", ".")
    return f"${entero_fmt},{dec}"


def refine_category(product_name: str, default_category: str) -> str:
    """Applies semantic refinements for mixed store listings (e.g. pets/burgers/meat)."""
    name_lower = (product_name or "").lower()
    if any(w in name_lower for w in ("whiskas", "felix", "cat chow", "catchow", "gatos", "gato")) or (
        "alimento" in name_lower and "gato" in name_lower
    ):
        return "gatos"
    if any(w in name_lower for w in ("pedigree", "dog chow", "dogchow", "perros", "perro", "pets class", "dentastix")) or (
        "alimento" in name_lower and "perro" in name_lower
    ):
        return "perros"
    if any(w in name_lower for w in ("hamburguesa", "hamburguesas", "medallon", "medallones", "paty")):
        return "hamburguesas"
    return default_category


def get_texto(elemento, selector: str) -> str:
    """Safely extracts text from a Scrapling selector."""
    try:
        nodos = elemento.css(selector)
        if nodos:
            try:
                tc = nodos[0].text_content
                if tc:
                    return re.sub(r"\s+", " ", tc).strip()
            except Exception:
                pass
            txt = nodos[0].text
            if txt:
                return re.sub(r"\s+", " ", txt).strip()
        nodos_txt = elemento.css(f"{selector} ::text")
        if nodos_txt:
            return re.sub(r"\s+", " ", nodos_txt.get("")).strip()
    except Exception:
        pass
    return ""


def normalize_url(url: str, base_origin: str) -> str:
    if not url:
        return ""
    url = str(url).strip()
    if url.startswith("//"):
        return "https:" + url
    if url.startswith("/"):
        return base_origin.rstrip("/") + url
    return url


def extract_image_url(elemento, base_origin: str, prefer_container: str | None = None) -> str:
    """Extracts the best non-inline image URL from a product card."""
    img = elemento.css(prefer_container) if prefer_container else None
    if not img:
        img = elemento.css("img.product-image-photo")
    if not img:
        img = elemento.css("img")
    if not img:
        return ""

    attrs = (
        "src",
        "data-src",
        "data-lazy",
        "data-lazy-src",
        "data-original",
        "data-url",
        "data-image",
        "data-img",
        "srcset",
        "data-srcset",
    )
    for attr in attrs:
        val = img[0].attrib.get(attr, "").strip() if hasattr(img[0], "attrib") else ""
        if not val:
            val = img.css(f"::attr({attr})").get("").strip()
        if not val or val.startswith("data:image"):
            continue
        if attr in ("srcset", "data-srcset"):
            val = val.split(",")[0].split(" ")[0].strip()
        return normalize_url(val, base_origin)
    return ""


def download_and_optimize_image(
    session: requests.Session,
    img_url: str,
    dest_path: Path,
    max_px: int = 500,
    quality: int = 82,
) -> bool:
    """Downloads an image, verifies it is valid raster data, optimizes and saves as WebP."""
    if not img_url or not img_url.startswith("http") or "data:image" in img_url:
        return False

    try:
        resp = session.get(img_url, timeout=15)
        if resp.status_code != 200 or len(resp.content) < 500:
            return False
        if resp.content[:1] == b"<":
            return False  # SVG or HTML error page

        with Image.open(io.BytesIO(resp.content)) as img:
            if img.mode in ("RGBA", "LA") or (img.mode == "P" and "transparency" in img.info):
                bg = Image.new("RGB", img.size, (255, 255, 255))
                rgba = img.convert("RGBA")
                bg.paste(rgba, (0, 0), rgba)
                img_rgb = bg
            else:
                img_rgb = img.convert("RGB")

            w, h = img_rgb.size
            if w > max_px or h > max_px:
                if w > h:
                    nw, nh = max_px, max(1, int(h * (max_px / w)))
                else:
                    nh, nw = max_px, max(1, int(w * (max_px / h)))
                img_rgb = img_rgb.resize((nw, nh), Image.Resampling.LANCZOS)

            dest_path.parent.mkdir(parents=True, exist_ok=True)
            img_rgb.save(dest_path, "WEBP", quality=quality)
        return True
    except Exception as exc:
        log(f"    ⚠ Error optimizando imagen ({img_url[:50]}): {exc}")
        return False


def is_valid_local_image(filepath: str) -> bool:
    if not filepath or filepath.startswith("http"):
        return False
    p = Path(filepath)
    if not p.exists() or p.stat().st_size < 500:
        return False
    try:
        with open(p, "rb") as f:
            head = f.read(12)
        if head[:1] == b"<":
            return False
        return head[:2] == b"\xff\xd8" or head[:4] == b"\x89PNG" or head[8:12] == b"WEBP" or p.stat().st_size > 2000
    except Exception:
        return False


def extract_vtex_or_magento(page, platform: str, scrolls: int) -> list[dict[str, Any]]:
    """Extracts raw product dicts from VTEX or Magento pages."""
    profile = PLATFORM_PROFILES[platform]
    cards = []
    for sel in profile["card_selectors"]:
        cards = page.css(sel)
        if cards:
            break

    raw: list[dict[str, Any]] = []
    for idx, card in enumerate(cards):
        titulo = ""
        for sel in profile["title_selectors"]:
            titulo = get_texto(card, sel)
            if titulo:
                break
        if not titulo:
            titulo = f"Producto_{idx}"

        precio_texto = ""
        for sel in profile["price_selectors"]:
            if profile["join_price_children"]:
                nodo = card.css(sel)
                if nodo:
                    txt = re.sub(r"\s+", "", "".join(nodo[0].css("::text").getall()).strip())
                    if re.search(r"\d", txt):
                        precio_texto = txt
                        break
            else:
                txt = get_texto(card, sel)
                if txt and re.search(r"\d", txt):
                    precio_texto = txt
                    break

        if not precio_texto:
            txt_clean = re.sub(r"\s+", "", card.text or "")
            m = re.search(r"\$[\d.,]+", txt_clean)
            if m:
                precio_texto = m.group()

        price_val = parse_price(precio_texto)
        img_url = extract_image_url(card, profile["referer"])

        raw.append(
            {
                "name": re.sub(r"\s+", " ", titulo).strip(),
                "price": price_val,
                "image_url": img_url,
            }
        )
    return raw


def _iter_json_ld(obj: Any):
    if isinstance(obj, list):
        for item in obj:
            yield from _iter_json_ld(item)
    elif isinstance(obj, dict):
        yield obj
        if obj.get("@graph"):
            yield from _iter_json_ld(obj["@graph"])


def _get_page_html(page) -> str:
    for attr in ("html", "get_content", "html_content", "body", "text"):
        try:
            val = getattr(page, attr)
            return val() if callable(val) else str(val)
        except Exception:
            pass
    return str(page)


def extract_laanonima(page) -> list[dict[str, Any]]:
    """Extracts La Anónima products via JSON-LD first, falling back to CSS cards."""
    html = _get_page_html(page)
    scripts = re.findall(
        r'<script[^>]*type=["\']application/ld\+json["\'][^>]*>(.*?)</script>',
        html,
        re.IGNORECASE | re.DOTALL,
    )

    raw: list[dict[str, Any]] = []
    for script in scripts:
        try:
            data = json.loads(script.strip())
        except json.JSONDecodeError:
            continue
        for block in _iter_json_ld(data):
            tipo = block.get("@type")
            is_list = "ItemList" in tipo if isinstance(tipo, list) else tipo == "ItemList"
            if not is_list:
                continue
            for prod in block.get("itemListElement", []):
                item = prod.get("item", prod) if isinstance(prod, dict) else {}
                if not isinstance(item, dict):
                    continue
                nombre = re.sub(r"\s+", " ", str(item.get("name", ""))).strip()
                imagen = item.get("image", "")
                if isinstance(imagen, list):
                    imagen = imagen[0] if imagen else ""
                offers = item.get("offers", {})
                precio = None
                if isinstance(offers, dict):
                    precio = offers.get("price") or offers.get("lowPrice")
                elif isinstance(offers, list) and offers and isinstance(offers[0], dict):
                    precio = offers[0].get("price") or offers[0].get("lowPrice")

                price_val = parse_price(precio)
                if nombre and price_val > 0:
                    raw.append(
                        {
                            "name": nombre,
                            "price": price_val,
                            "image_url": normalize_url(str(imagen), "https://www.laanonima.com.ar"),
                        }
                    )

    if raw:
        return raw

    # CSS fallback
    cards = []
    for sel in ("div.cuerpo.item", '[class*="producto"]', "div.item", 'article[class*="product"]'):
        cards = page.css(sel)
        if cards:
            break

    for idx, card in enumerate(cards):
        titulo = (
            get_texto(card, '[class*="titulo"]')
            or get_texto(card, "h2")
            or get_texto(card, "h3")
            or get_texto(card, "h4")
            or get_texto(card, "a")
            or f"Producto_{idx}"
        )
        precio_txt = (
            get_texto(card, '[class*="precio"]')
            or get_texto(card, '[class*="price"]')
            or get_texto(card, '[id*="price"]')
        )
        if not precio_txt:
            m = re.search(r"\$\s*[\d]{1,3}(?:[.,]\d{3})*(?:[.,]\d{1,2})?", card.text or "")
            if m:
                precio_txt = m.group()
        price_val = parse_price(precio_txt)
        img_url = extract_image_url(card, "https://www.laanonima.com.ar", prefer_container="div.imagen img")
        raw.append(
            {
                "name": re.sub(r"\s+", " ", titulo).strip(),
                "price": price_val,
                "image_url": img_url,
            }
        )
    return raw


def scrape_target(
    market_key: str,
    market_cfg: dict[str, Any],
    target: dict[str, Any],
    settings: dict[str, Any],
    max_override: int | None = None,
) -> list[dict[str, Any]]:
    """Scrapes one URL target, downloads/optimizes top-N images, returns clean JSON records."""
    from scrapling.fetchers import DynamicFetcher

    platform = market_cfg["platform"]
    market_id = market_cfg["market_id"]
    url = target["url"]
    scrolls = int(target.get("scrolls", market_cfg.get("scrolls", 12)))
    max_products = int(max_override or target.get("max_products", market_cfg.get("max_products", 10)))
    postal_code = market_cfg.get("postal_code", "9100")

    def page_action(page):
        if platform == "laanonima":
            try:
                page.wait_for_selector('xpath=//*[@id="btnCerrarNotificacion"]/img', timeout=5000)
                page.click('xpath=//*[@id="btnCerrarNotificacion"]/img')
                page.wait_for_timeout(1200)
            except Exception:
                pass
            try:
                page.wait_for_selector("#idCodigoPostalUnificado", timeout=7000)
                campo = page.locator("#idCodigoPostalUnificado")
                campo.fill(postal_code)
                campo.press("Enter")
                page.wait_for_timeout(2500)
                page.reload()
                try:
                    page.wait_for_load_state("networkidle", timeout=15000)
                except Exception:
                    page.wait_for_load_state("domcontentloaded")
                page.wait_for_timeout(2500)
            except Exception as exc:
                log(f"    ⚠ CP La Anónima no aplicado: {exc}")
            for _ in range(scrolls):
                page.evaluate("window.scrollTo(0, document.body.scrollHeight)")
                page.wait_for_timeout(1800)
        else:
            cookie_sel = PLATFORM_PROFILES[platform]["cookie_selector"]
            if cookie_sel:
                try:
                    page.wait_for_selector(cookie_sel, timeout=5000)
                    page.click(cookie_sel)
                    page.wait_for_timeout(1500)
                except Exception:
                    pass
            for _ in range(scrolls):
                page.evaluate("window.scrollBy(0, document.body.scrollHeight / 10)")
                page.wait_for_timeout(2200)
            page.wait_for_timeout(2500)
        return page

    log(f"▶ Scraping [{market_key}] {target['id']} -> {url}")
    page = DynamicFetcher.fetch(url, headless=True, network_idle=True, page_action=page_action)

    if platform == "laanonima":
        raw_items = extract_laanonima(page)
    else:
        raw_items = extract_vtex_or_magento(page, platform, scrolls)

    # Filter valid prices and sort ascending, keep top N
    valid_items = [x for x in raw_items if x["price"] > 0 and x["name"]]
    valid_items.sort(key=lambda x: x["price"])
    top_items = valid_items[:max_products]

    # Deduplicate within same scrape by normalized name
    seen_names: set[str] = set()
    unique_top: list[dict[str, Any]] = []
    for item in top_items:
        key = item["name"].lower()
        if key not in seen_names:
            seen_names.add(key)
            unique_top.append(item)

    session = requests.Session()
    referer = "https://www.laanonima.com.ar/" if platform == "laanonima" else PLATFORM_PROFILES[platform]["referer"]
    session.headers.update(
        {
            "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36",
            "Referer": referer,
        }
    )

    images_root = Path(settings["images_dir"]) / market_key
    max_px = int(settings.get("image_max_px", 500))
    quality = int(settings.get("image_quality", 82))
    scraped_at = datetime.datetime.now().strftime("%Y-%m-%d")

    results: list[dict[str, Any]] = []
    for item in unique_top:
        slug = slugify(item["name"])
        webp_rel = f"images/{market_key}/{slug}.webp"
        webp_path = Path(webp_rel)

        img_ok = False
        if item["image_url"]:
            img_ok = download_and_optimize_image(session, item["image_url"], webp_path, max_px=max_px, quality=quality)

        final_image = webp_rel if img_ok else (item["image_url"] or FALLBACK_IMAGE)
        cat = refine_category(item["name"], target["category"])

        record: dict[str, Any] = {
            "name": item["name"],
            "price": round(float(item["price"]), 2),
            "market": market_id,
            "category": cat,
            "image": final_image,
            "image_url": item["image_url"] or "",
            "scraped_at": scraped_at,
        }
        if target.get("tags"):
            record["tags"] = list(target["tags"])
        results.append(record)

    raw_dir = Path(settings["raw_json_dir"]) / market_key
    raw_dir.mkdir(parents=True, exist_ok=True)
    target_json_path = raw_dir / f"{target['id']}.json"
    with open(target_json_path, "w", encoding="utf-8") as f:
        json.dump(results, f, ensure_ascii=False, indent=2)

    log(f"  ✓ {len(results)} productos guardados en {target_json_path}")
    return results


def build_offers(products: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Selects 4 diverse, valid-image best-price offers across key categories."""
    pool = [p for p in products if p.get("price", 0) > 0 and p.get("image") and "via.placeholder" not in p["image"]]
    if len(pool) < 4:
        pool = [p for p in products if p.get("price", 0) > 0]

    highlight_cats = [
        "aceite", "leches", "carnes", "arroz", "harinas",
        "aguas", "gaseosas", "limpieza", "snacks", "cervezas", "cereales", "cafes",
    ]
    offers: list[dict[str, Any]] = []
    used_ids: set[int] = set()

    for cat in highlight_cats:
        if len(offers) >= 4:
            break
        cat_prods = sorted((p for p in pool if p.get("category") == cat), key=lambda x: x["price"])
        if cat_prods:
            chosen = cat_prods[0]
            if chosen["id"] not in used_ids:
                offers.append(chosen)
                used_ids.add(chosen["id"])

    if len(offers) < 4:
        for p in sorted(pool, key=lambda x: x["price"]):
            if len(offers) >= 4:
                break
            if p["id"] not in used_ids:
                offers.append(p)
                used_ids.add(p["id"])

    return offers


def rebuild_web_database(settings: dict[str, Any]) -> None:
    """
    Merges existing products.json history with all JSON files in datos_json/,
    normalizes image paths, and writes products.json + split data/ files.
    """
    products_path = Path(settings["products_file"])
    raw_json_dir = Path(settings["raw_json_dir"])
    web_data_dir = Path(settings["web_data_dir"])
    today_str = datetime.datetime.now().strftime("%Y-%m-%d")

    merged: dict[str, dict[str, Any]] = {}

    # 1. Load existing database to keep full price history and unscraped markets
    if products_path.exists():
        try:
            with open(products_path, "r", encoding="utf-8") as f:
                old_list = json.load(f)
            for p in old_list:
                name = re.sub(r"\s+", " ", str(p.get("name", ""))).strip()
                market = p.get("market", "")
                if not name or not market:
                    continue
                img = str(p.get("image", "")).replace("\\", "/")
                if img and not img.startswith("http") and not is_valid_local_image(img):
                    img = p.get("image_url") or FALLBACK_IMAGE
                key = f"{name.lower()}__{market}"
                entry: dict[str, Any] = {
                    "name": name,
                    "price": round(float(p.get("price", 0)), 2),
                    "market": market,
                    "category": p.get("category", "all"),
                    "image": img or FALLBACK_IMAGE,
                    "history": p.get("history", []),
                }
                if p.get("image_url"):
                    entry["image_url"] = p["image_url"]
                if p.get("tags"):
                    entry["tags"] = p["tags"]
                merged[key] = entry
        except Exception as exc:
            log(f"⚠ No se pudo leer {products_path}: {exc}")

    # 2. Merge fresh JSONs from datos_json/<market>/<target>.json
    if raw_json_dir.exists():
        for json_file in sorted(glob.glob(str(raw_json_dir / "*" / "*.json"))):
            try:
                with open(json_file, "r", encoding="utf-8") as f:
                    items = json.load(f)
                for item in items:
                    name = re.sub(r"\s+", " ", str(item.get("name", ""))).strip()
                    market = item.get("market", "")
                    price = round(float(item.get("price", 0)), 2)
                    if not name or not market or price <= 0:
                        continue

                    key = f"{name.lower()}__{market}"
                    date_str = item.get("scraped_at") or today_str
                    img = str(item.get("image", "")).replace("\\", "/") or FALLBACK_IMAGE
                    cat = item.get("category", "all")

                    if key in merged:
                        existing = merged[key]
                        history = existing.get("history", [])
                        if not history:
                            history.append({"date": date_str, "price": price})
                        elif history[-1]["date"] == date_str:
                            history[-1]["price"] = price
                        elif date_str > history[-1]["date"] and history[-1]["price"] != price:
                            history.append({"date": date_str, "price": price})
                        existing["price"] = price
                        existing["history"] = history
                        if img != FALLBACK_IMAGE:
                            existing["image"] = img
                        if item.get("image_url"):
                            existing["image_url"] = item["image_url"]
                        if existing.get("category") == "all" and cat != "all":
                            existing["category"] = cat
                        if item.get("tags"):
                            existing_tags = set(existing.get("tags", []))
                            existing_tags.update(item["tags"])
                            existing["tags"] = sorted(existing_tags)
                    else:
                        new_entry: dict[str, Any] = {
                            "name": name,
                            "price": price,
                            "market": market,
                            "category": cat,
                            "image": img,
                            "history": [{"date": date_str, "price": price}],
                        }
                        if item.get("image_url"):
                            new_entry["image_url"] = item["image_url"]
                        if item.get("tags"):
                            new_entry["tags"] = list(item["tags"])
                        merged[key] = new_entry
            except Exception as exc:
                log(f"⚠ Error leyendo {json_file}: {exc}")

    # Assign sequential IDs
    all_products: list[dict[str, Any]] = []
    for idx, prod in enumerate(merged.values(), start=1):
        prod_with_id = {"id": idx, **prod}
        all_products.append(prod_with_id)

    # Save compact products.json
    with open(products_path, "w", encoding="utf-8") as f:
        json.dump(all_products, f, ensure_ascii=False, separators=(",", ":"))

    # Compute metadata & split by category
    latest_date = ""
    by_category: dict[str, list[dict[str, Any]]] = {}
    market_counts: dict[str, int] = {}
    sintacc_items: list[dict[str, Any]] = []

    for p in all_products:
        for h in p.get("history", []):
            if h.get("date", "") > latest_date:
                latest_date = h["date"]
        cat = p.get("category", "all")
        by_category.setdefault(cat, []).append(p)
        m = p.get("market", "unknown")
        market_counts[m] = market_counts.get(m, 0) + 1

        nl = p["name"].lower()
        if "sintacc" in p.get("tags", []) or any(t in nl for t in ("sin tacc", "s/tacc", "s. tacc", "s tacc")):
            sintacc_items.append(p)

    cat_dir = web_data_dir / "categories"
    cat_dir.mkdir(parents=True, exist_ok=True)
    for cat, items in by_category.items():
        safe_cat = cat.replace("ñ", "n")
        with open(cat_dir / f"{safe_cat}.json", "w", encoding="utf-8") as f:
            json.dump(items, f, ensure_ascii=False, separators=(",", ":"))

    with open(cat_dir / "sintacc.json", "w", encoding="utf-8") as f:
        json.dump(sintacc_items, f, ensure_ascii=False, separators=(",", ":"))

    meta = {
        "lastUpdate": latest_date or today_str,
        "totalProducts": len(all_products),
        "markets": market_counts,
        "categories": {cat: len(items) for cat, items in sorted(by_category.items())},
        "sintaccCount": len(sintacc_items),
        "offers": build_offers(all_products),
    }
    web_data_dir.mkdir(parents=True, exist_ok=True)
    with open(web_data_dir / "meta.json", "w", encoding="utf-8") as f:
        json.dump(meta, f, ensure_ascii=False, separators=(",", ":"))

    log(f"✓ Base reconstruida: {len(all_products)} productos | Última fecha: {meta['lastUpdate']}")
    log(f"  → {products_path} + {web_data_dir}/meta.json + {len(by_category)} categorías en {cat_dir}")


def main() -> None:
    parser = argparse.ArgumentParser(description="SuperPrecios - Scraper Unificado y Generador JSON")
    parser.add_argument("--config", default="scrapers_config.json", help="Ruta al JSON de configuración")
    parser.add_argument("--market", nargs="*", help="Filtrar supermercados (ej: carrefour vea)")
    parser.add_argument("--category", nargs="*", help="Filtrar categorías o IDs (ej: aceite leches)")
    parser.add_argument("--max-products", type=int, help="Sobrescribir cantidad de productos por URL")
    parser.add_argument("--no-delay", action="store_true", help="Sin pausa aleatoria entre URLs")
    parser.add_argument("--rebuild-only", action="store_true", help="Solo reconstruir JSON web sin scrapear")
    args = parser.parse_args()

    with open(args.config, "r", encoding="utf-8") as f:
        config = json.load(f)

    settings = config["settings"]

    if not args.rebuild_only:
        supermarkets = config["supermarkets"]
        selected_markets = set(m.lower() for m in args.market) if args.market else None
        selected_cats = set(c.lower() for c in args.category) if args.category else None
        pausa_min = int(settings.get("pausa_min_seg", 25))
        pausa_max = int(settings.get("pausa_max_seg", 50))

        jobs: list[tuple[str, dict[str, Any], dict[str, Any]]] = []
        for mkey, mcfg in supermarkets.items():
            if selected_markets and mkey.lower() not in selected_markets:
                continue
            for target in mcfg["targets"]:
                if selected_cats:
                    if target["category"].lower() not in selected_cats and target["id"].lower() not in selected_cats:
                        continue
                jobs.append((mkey, mcfg, target))

        log(f"Iniciando {len(jobs)} tareas de scraping...")
        market_results: dict[str, list[dict[str, Any]]] = {}
        ok_count = 0
        err_count = 0

        for idx, (mkey, mcfg, target) in enumerate(jobs, start=1):
            log(f"\n[{idx}/{len(jobs)}] {mkey.upper()} - {target['id']}")
            try:
                res = scrape_target(mkey, mcfg, target, settings, max_override=args.max_products)
                market_results.setdefault(mkey, []).extend(res)
                ok_count += 1
            except Exception as exc:
                log(f"  ❌ Error en {mkey}/{target['id']}: {exc}")
                err_count += 1

            if idx < len(jobs) and not args.no_delay:
                wait_s = random.randint(pausa_min, pausa_max)
                log(f"  💤 Esperando {wait_s}s...")
                time.sleep(wait_s)

        # Save consolidated JSON per scraped supermarket
        raw_dir = Path(settings["raw_json_dir"])
        for mkey, items in market_results.items():
            with open(raw_dir / f"{mkey}.json", "w", encoding="utf-8") as f:
                json.dump(items, f, ensure_ascii=False, indent=2)

        log(f"\nResumen scraping: {ok_count} OK / {err_count} errores")

    rebuild_web_database(settings)


if __name__ == "__main__":
    main()
