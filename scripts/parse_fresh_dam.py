"""Parse DAM's Bengali HTML report tables, including HTML saved as .xls."""

from datetime import datetime
from pathlib import Path
import re
import unicodedata

from bs4 import BeautifulSoup
import pandas as pd

FRESH = Path(__file__).resolve().parents[1] / "data/fresh"
DIGITS = str.maketrans("০১২৩৪৫৬৭৮৯", "0123456789")


def normalize(text):
    return unicodedata.normalize("NFC", " ".join(text.split())).translate(DIGITS)


PRODUCTS = {
    normalize(k): v
    for k, v in {
        "ছোলা (আস্ত)": "Chickpea",
        "শসা-দেশি": "Cucumber",
        "রসুন (দেশীয়)": "Garlic Local",
        "রসুন (দেশীয়) -বড়": "Garlic Local",
        "কাঁচা মরিচ (দেশীয়)": "Green Chilli",
        "মিষ্টি কুমড়া": "Sweet Pumpkin",
    }.items()
}


def bounds(text, divisor):
    match = re.fullmatch(
        r"(\d+(?:\.\d+)?)\s*--\s*(\d+(?:\.\d+)?)", text.replace(",", "")
    )
    if not match:
        raise ValueError(f"Invalid price range {text!r}")
    low, high = (float(value) / divisor for value in match.groups())
    if not 10 <= low <= high <= 500:
        raise ValueError(f"Unexpected BDT/kg bounds {low}, {high}")
    return low, high


def parse(path):
    content = path.read_bytes()
    if not content.strip():
        return
    soup = BeautifulSoup(content, "html.parser", from_encoding="utf-8")
    for table in soup.find_all("table"):
        market = date = None
        for tr in table.find_all("tr"):
            if tr.find_parent("table") is not table:
                continue
            row = [
                normalize(cell.get_text(" ", strip=True))
                for cell in tr.find_all(["td", "th"], recursive=False)
            ]
            if len(row) == 1:
                label, _, value = row[0].partition(":")
                if label.strip() == "বাজার":
                    market = value.strip()
                elif label.strip() == normalize("মূল্যের তারিখ"):
                    date = (
                        datetime.strptime(value.strip(), "%d/%m/%Y").date().isoformat()
                    )
            if len(row) < 3 or row[2] not in PRODUCTS:
                continue
            if len(row) != 7 or not date or not market:
                raise ValueError(f"Incomplete report in {path.name}: {row}")
            if row[3] != "কিলোগ্রাম" or row[5] not in {"কুইন্টাল", "কিলোগ্রাম"}:
                raise ValueError(f"Unexpected units in {path.name}: {row}")
            rmin, rmax = bounds(row[4], 1)
            wmin, wmax = bounds(row[6], 100 if row[5] == "কুইন্টাল" else 1)
            yield date, market, PRODUCTS[row[2]], wmin, wmax, rmin, rmax


def main():
    records = []
    for path in sorted((FRESH / "evidence_screenshots").rglob("*")):
        if path.is_file() and path.suffix.lower() in {".html", ".htm", ".xls"}:
            rows = list(parse(path))
            print(f"{path.name}: {len(rows)} target records")
            records.extend(rows)
    keys = ["date", "product_name"]
    df = pd.DataFrame(
        records,
        columns=[
            "date",
            "market",
            "product_name",
            "wholesale_min",
            "wholesale_max",
            "retail_min",
            "retail_max",
        ],
    ).drop_duplicates()
    if df.empty or df.duplicated(keys).any():
        raise ValueError(
            "No records or conflicting market/price observations for a product-date"
        )
    for market_type in ["retail", "wholesale"]:
        df[f"{market_type}_mid"] = (
            df[f"{market_type}_min"] + df[f"{market_type}_max"]
        ) / 2
    df["markup_bdt"] = df.retail_mid - df.wholesale_mid
    df["markup_pct"] = 100 * df.markup_bdt / df.wholesale_mid
    df = df.sort_values(keys)
    df.to_csv(FRESH / "fresh_dam_records.csv", index=False)
    demo = df.rename(columns={"retail_mid": "quoted_retail_price"})
    demo[
        [
            "product_name",
            "date",
            "wholesale_min",
            "wholesale_max",
            "quoted_retail_price",
        ]
    ].to_csv(FRESH / "fresh_demo_batch_upload.csv", index=False)
    print(f"Saved {len(df)} rows across {df.date.nunique()} dates")


if __name__ == "__main__":
    main()
