import requests
import json
import csv
from pathlib import Path

def scrape_daily_sugar():
    """Fetches the FDA daily value for added sugars from the official sugar.org blog."""
    url = "https://www.sugar.org/blog/making-sense-of-added-sugars-on-the-new-nutrition-facts-label/"
    headers = {"User-Agent": "StudentProject/1.0"}
    try:
        res = requests.get(url, headers=headers)
        res.raise_for_status()
        text = res.text
        marker = "the Daily Value is "
        idx = text.find(marker)
        if idx != -1:
            chunk = text[idx + len(marker): idx + len(marker) + 10]
            return float(chunk.split()[0])
    except requests.exceptions.RequestException:
        pass
    return 50.0

def parse_quantity(val):
    """Safely extracts numeric values from unstructured quantity strings."""
    if not val: 
        return None
    digits = ""
    for char in str(val):
        if char.isdigit() or char == '.':
            digits += char
        elif digits: 
            break
    try: 
        return float(digits)
    except: 
        return None

def main():
    """Main execution block for the Pantry Audit pipeline."""
    daily_sugar = scrape_daily_sugar()
    
    api_url = "https://world.openfoodfacts.org/api/v2/search"
    params = {"categories_tags_en": "breakfast-cereals", "page_size": 100}
    headers = {"User-Agent": "StudentProject/1.0 (student@example.com)"}
    data = requests.get(api_url, params=params, headers=headers).json()
    products = data.get("products", [])

    warehouse_data = {}
    log_path = Path("data/raw/warehouse_scan_log.csv")
    if log_path.exists():
        with open(log_path, "r", encoding="utf-8") as f:
            for row in csv.DictReader(f):
                warehouse_data[row["barcode"]] = row

    cleaned_records = []
    sugar_pct_list = []
    
    for p in products:
        barcode = str(p.get("code", "")).strip()
        sugars = p.get("nutriments", {}).get("sugars_100g")
        
        if sugars is None: 
            continue
            
        sugar_pct_dv = (sugars / daily_sugar) * 100
        high_sugar_flag = 1 if sugar_pct_dv >= 20 else 0
        sugar_tier = "low" if sugar_pct_dv < 5 else "high" if sugar_pct_dv >= 20 else "moderate"
        
        record = {
            "barcode": barcode,
            "product_name": p.get("product_name", ""),
            "sugars_100g": sugars,
            "sugar_pct_dv": sugar_pct_dv,
            "sugar_tier": sugar_tier,
            "high_sugar_flag": high_sugar_flag,
            "warehouse_shelf": warehouse_data.get(barcode, {}).get("shelf_location", "Unknown")
        }
        cleaned_records.append(record)
        sugar_pct_list.append(sugar_pct_dv)

    if sugar_pct_list:
        min_sugar = min(sugar_pct_list)
        max_sugar = max(sugar_pct_list)
        for record in cleaned_records:
            val = record["sugar_pct_dv"]
            if max_sugar > min_sugar:
                record["scaled_sugar_pct_dv"] = (val - min_sugar) / (max_sugar - min_sugar)
            else:
                record["scaled_sugar_pct_dv"] = 0.0

    out_path = Path("data/processed/clean_data.csv")
    out_path.parent.mkdir(parents=True, exist_ok=True)
    
    if cleaned_records:
        with open(out_path, "w", newline="", encoding="utf-8") as f:
            writer = csv.DictWriter(f, fieldnames=cleaned_records[0].keys())
            writer.writeheader()
            writer.writerows(cleaned_records)
            print(f"Pipeline Executed Successfully! Processed {len(cleaned_records)} records.")

if __name__ == "__main__":
    main()