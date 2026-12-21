"""Recheck the public JLCPCB catalogue for the codes in the existing board set.

Only public product pages are fetched, one at a time. No credentials or design
files are sent. This is a dated indicator, never a quote or reservation.
"""

import argparse
import json
import re
import time
from datetime import UTC, datetime
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.request import urlopen

if __package__:
    from . import pcb_sourcing as pcb
else:
    import pcb_sourcing as pcb


def extract(page, expected):
    """Require identical identity and availability in both product representations."""
    code = expected["code"]
    products = [
        json.loads(raw)
        for raw in re.findall(r'<script type="application/ld\+json">(.*?)</script>', page, re.DOTALL)
    ]
    products = [p for p in products if p.get("@type") == "Product" and p.get("sku") == code]
    # Page data can be split between several script tags. Decode as JSON only.
    chunks = re.findall(r"<script>self\.__next_f\.push\((\[1,.*?\])\)</script>", page)
    payload = "".join(json.loads(chunk)[1] for chunk in chunks)
    marker = '"componentInfo":'
    infos = [
        json.JSONDecoder().raw_decode(payload, m.end())[0]
        for m in re.finditer(marker, payload)
        if payload.startswith('{"componentCode":"' + code + '",', m.end())
    ]
    if len(products) != 1 or not infos:
        raise ValueError(f"Unrecognised JLCPCB page for {code}")
    product = products[0]
    stock = infos[0]["overseasStockCount"]
    if (
        type(stock) is not int
        or stock < 0
        or product["mpn"] != expected["mpn"]
        or product["brand"]["name"] != expected["brand"]
        or product["offers"]["availability"] != "https://schema.org/" + ("InStock" if stock else "OutOfStock")
        or any(
            info["componentCode"] != code
            or info["componentModelEn"] != expected["mpn"]
            or info["componentBrandEn"] != expected["brand"]
            or info["componentLibraryType"] != {"Basic": "base", "Extended": "expand"}[expected["class"]]
            or info["overseasStockCount"] != stock
            for info in infos
        )
    ):
        raise ValueError(f"Check MPN, manufacturer, class and stock for {code}")
    return stock


def download(code):
    for attempt in range(2):
        try:
            with urlopen(pcb.JLC + code, timeout=30) as response:
                return response.read().decode("utf-8")
        except (TimeoutError, URLError) as error:
            if attempt or (isinstance(error, HTTPError) and error.code < 500):
                raise
            time.sleep(3)


def refresh(out):
    if out.exists():
        raise ValueError("Use a new file for the updated counts")
    original = pcb.load_stock()
    result = []
    for i, (code, row) in enumerate(original.items(), 1):
        if i > 1:
            time.sleep(1)
        qty = extract(download(code), row)
        stamp = datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")
        print(f"{i}/{len(original)} {code} {row['mpn']} {row['stock']} -> {qty}", flush=True)
        result.append({**row, "stock": qty, "as_of_utc": stamp})
    out.parent.mkdir(parents=True, exist_ok=True)
    pcb.write_csv(out, pcb.STOCK_FIELDS, result)
    print(out)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--out", type=Path, required=True, help="New CSV, separate from the archived snapshot"
    )
    refresh(parser.parse_args().out)
