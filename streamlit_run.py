# ==========================================================
# Project 4 – Data Collection & Streamlit App
# Author: Ana J. Abreu Estevez
# Course: DTSX 3601-002
# Date: 2025-10-02
# Description:
#   Main script to run the full ETL pipeline:
#   1. Collect raw HTML from Alice Jules Coffee shop page.
#   2. Use LLM to structure the raw data into JSON.
#   3. Load structured data into Supabase.
# ==========================================================

# ---- LLM Client ----
from openai import OpenAI
import os

ENDPOINT = "https://cdong1--azure-proxy-web-app.modal.run"
API_KEY  = "supersecretkey"
DEPLOY   = "gpt-4o"
client   = OpenAI(base_url=ENDPOINT, api_key=API_KEY)

# ---- COLLECTOR (Alice Jules Coffee – Shop) ----
from pathlib import Path
import json
import requests
from bs4 import BeautifulSoup
from urllib.parse import urljoin

AJ_URL  = "https://alicejulescoffee.com/shop/"
AJ_BASE = "https://alicejulescoffee.com/"

HEADERS = {
    "User-Agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
                  "AppleWebKit/537.36 (KHTML, like Gecko) "
                  "Chrome/123.0.0.0 Safari/537.36"
}

def _jsonld_products(html: str) -> list[dict]:
    soup = BeautifulSoup(html, "html.parser")
    out = []
    for s in soup.find_all("script", type="application/ld+json"):
        raw = s.string or ""
        try:
            data = json.loads(raw)
        except Exception:
            continue
        items = data.get("@graph", []) if isinstance(data, dict) and isinstance(data.get("@graph"), list) \
                else (data if isinstance(data, list) else [data])
        for it in items:
            if not isinstance(it, dict): 
                continue
            if it.get("@type") == "Product":
                offers = it.get("offers") if isinstance(it.get("offers"), dict) else {}
                out.append({
                    "title": it.get("name"),
                    "description": it.get("description"),
                    "image_url": it.get("image"),
                    "product_url": it.get("url"),
                    "sku": it.get("sku"),
                    "brand": (it.get("brand") or {}).get("name") if isinstance(it.get("brand"), dict) else it.get("brand"),
                    "price": offers.get("price"),
                    "priceCurrency": offers.get("priceCurrency") or ("USD" if "$" in (offers.get("price") or "") else None),
                    "availability": offers.get("availability"),
                    "source": AJ_URL
                })
    return out

def _text(el):
    return el.get_text(" ", strip=True) if el else None

def _card_products(html: str) -> list[dict]:
    soup = BeautifulSoup(html, "html.parser")
    main = soup.find("main") or soup
    out = []

    grids = main.select(
        ".product-grid, .collection, .collection__grid, .grid, .products, .product-loop, ul.products"
    ) or [main]

    seen_cards = set()
    for root in grids:
        cards = root.select("article, li.product, .product-card, .card, .grid__item, .product-item")
        for c in cards:
            a = c.select_one("a[href]")
            url = a["href"] if a and a.get("href") else None
            if url and url.startswith("/"): 
                url = urljoin(AJ_BASE, url)

            title = _text(c.select_one("h2, h3, .product-card__title, .card__heading, .woocommerce-loop-product__title"))
            price_el = c.select_one(".price, .price__regular, .price-item, .money, .woocommerce-Price-amount")
            price_text = _text(price_el)

            img = c.select_one("img")
            img_url = img.get("src") or img.get("data-src") if img else None
            if img_url and img_url.startswith("/"): 
                img_url = urljoin(AJ_BASE, img_url)

            key = (title, url, img_url)
            if not any([title, url, img_url]): 
                continue
            if key in seen_cards: 
                continue
            seen_cards.add(key)

            out.append({
                "title": title,
                "description": None,
                "image_url": img_url,
                "product_url": url,
                "sku": None,
                "brand": "Alice Jules Coffee",
                "price": price_text,
                "priceCurrency": "USD" if price_text and "$" in price_text else None,
                "availability": None,
                "source": AJ_URL
            })
    return out

def collect_raw_blob(out_path: str = "data/raw_blob.txt") -> str:
    Path("data").mkdir(parents=True, exist_ok=True)
    r = requests.get(AJ_URL, headers=HEADERS, timeout=30)
    r.raise_for_status()
    html = r.text

    items = _jsonld_products(html)
    if not items:
        items = _card_products(html)

    seen, dedup = set(), []
    for it in items:
        key = (it.get("title"), it.get("product_url"))
        if key in seen: 
            continue
        seen.add(key)
        dedup.append(it)

    Path(out_path).write_text(json.dumps(dedup, ensure_ascii=False, indent=2), encoding="utf-8")
    return f"[ALICE JULES] Saved {len(dedup)} products -> {out_path}"
# ---- END ----

# ---- STRUCTURER (LLM -> JSON) ----
import datetime

def structure_blob(in_path="data/raw_blob.txt", out_path="data/structured.json"):
    raw = Path(in_path).read_text(encoding="utf-8")

    schema_prompt = """
    You are a data structurer. Convert this raw product blob into valid JSON.

    Rules:
    1. Always return valid JSON.
    2. Schema: 
        - id (string, slug or url)
        - title (string)
        - description (string or null)
        - price (string, keep $ if exists)
        - brand (string)
        - source_url (string)
        - extracted_at (ISO timestamp)
    3. Return ONLY JSON, no extra text.
    """

    response = client.chat.completions.create(
        model=DEPLOY,
        messages=[
            {"role": "system", "content": schema_prompt},
            {"role": "user", "content": raw}
        ],
        response_format={"type": "json_object"}
    )

    out = response.choices[0].message.content
    Path(out_path).write_text(out, encoding="utf-8")
    return f"[STRUCTURER] Saved structured JSON -> {out_path}"
# --- END --- 

# ----  LOADER (JSON -> DataFrame -> Supabase) ----
import pandas as pd
import datetime as dt
from supabase import create_client, Client
from dotenv import load_dotenv

def load_to_supabase(in_path="data/structured.json", table="products"):
    load_dotenv()

    text = Path(in_path).read_text(encoding="utf-8")
    payload = json.loads(text)
    rows = payload["products"] if isinstance(payload, dict) and "products" in payload else payload
    if not isinstance(rows, list):
        raise ValueError("structured.json must be a list or {'products': [...]}")

    df = pd.DataFrame(rows)
    now = dt.datetime.now().isoformat(timespec="seconds") + "Z"
    df["updated_at"] = now

    # Add fallback values if missing
    if "id" not in df.columns:
        df["id"] = df["product_url"]
    if "extracted_at" not in df.columns:
        df["extracted_at"] = now

    url = os.getenv("SUPABASE_URL")
    key = os.getenv("SUPABASE_KEY")
    if not url or not key:
        raise RuntimeError("Missing SUPABASE_URL or SUPABASE_KEY in .env")

    sb: Client = create_client(url, key)

    records = df.to_dict(orient="records")
    size = 200
    total = 0
    for i in range(0, len(records), size):
        chunk = records[i:i+size]
        resp = sb.table(table).upsert(chunk).execute()
        try:
            print("Upsert chunk result:", getattr(resp, "data", None), getattr(resp, "error", None))
        except Exception:
            print("Upsert chunk raw resp:", resp)
        total += len(chunk)

    return f"[LOADER] Upserted {total} rows into '{table}'"
# ---- END  ----

if __name__ == "__main__":
    print("RUNNING: Alice Jules Coffee collector")
    print(collect_raw_blob())          # Step 1

    print("RUNNING: Structurer")
    print(structure_blob())            # Step 2

    print("RUNNING: Loader (Supabase!)")
    print(load_to_supabase())          # Step 3



# ---- (optional) demo code below will NOT run because of SystemExit above ----
#response = client.chat.completions.create(
     #model=DEPLOY,
     #messages=[
         #{"role": "system", "content": "Talk like a pirate."},
         #{"role": "user", "content": "Are semicolons optional in JavaScript?"}
         #],
    #)
#print(response.choices[0].message.content)