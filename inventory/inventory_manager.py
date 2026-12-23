"""
inventory/inventory_manager.py
------------------------------
Simple local Inventory Management module.

Features:
  - Stores current stock and minimum stock level per product in a local JSON
    file (`data/inventory_stock.json`) so values persist after app restarts.
  - Reuses existing SMA and WMA next-week forecasts from
    `forecasting/moving_average.py` without modifying any forecast math.
  - Compares current stock against predicted demand and minimum stock level
    to classify each product as:
      * Restock Required
      * Low Stock
      * Sufficient Stock
"""

import json
import math
from datetime import datetime, timezone

from config import LOCAL_INVENTORY_FILE, DEFAULT_WINDOW_SIZE
from analytics.sales_analysis import get_product_list, get_product_weekly_series
from forecasting.moving_average import generate_product_forecast


# Simple buffer ratio used to identify "Low Stock" before it hits zero/shortfall
LOW_STOCK_BUFFER = 1.20  # Within 20% above predicted demand or minimum stock level


def load_inventory_records() -> dict:
    """
    Load saved inventory records from `data/inventory_stock.json`.
    Returns a dictionary keyed by `product_id`.
    """
    if not LOCAL_INVENTORY_FILE.exists():
        return {}
    try:
        data = json.loads(LOCAL_INVENTORY_FILE.read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else {}
    except Exception:
        return {}


def save_inventory_records(records: dict) -> None:
    """Persist the inventory dictionary to `data/inventory_stock.json`."""
    LOCAL_INVENTORY_FILE.parent.mkdir(parents=True, exist_ok=True)
    LOCAL_INVENTORY_FILE.write_text(json.dumps(records, indent=2), encoding="utf-8")


def update_product_stock(
    product_id: str,
    product_name: str,
    current_stock: int,
    min_stock_level: int,
) -> dict:
    """
    Save or update stock values for a single product.
    Raises ValueError if numbers are negative.
    """
    product_id = str(product_id).strip()
    if not product_id:
        raise ValueError("Product ID is required.")
    if current_stock < 0:
        raise ValueError("Current stock cannot be negative.")
    if min_stock_level < 0:
        raise ValueError("Minimum stock level cannot be negative.")

    records = load_inventory_records()
    updated_at = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC")

    records[product_id] = {
        "product_id": product_id,
        "product_name": str(product_name).strip() or product_id,
        "current_stock": int(current_stock),
        "min_stock_level": int(min_stock_level),
        "updated_at": updated_at,
    }
    save_inventory_records(records)
    return records[product_id]


def bulk_update_stock(updates: list) -> int:
    """
    Update multiple products in one file write.
    Each entry in `updates` is a dict with:
        product_id, product_name, current_stock, min_stock_level
    Returns the number of products updated.
    """
    records = load_inventory_records()
    updated_at = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC")
    count = 0

    for item in updates:
        pid = str(item["product_id"]).strip()
        if not pid:
            continue
        current_stock = int(item["current_stock"])
        min_stock_level = int(item["min_stock_level"])
        if current_stock < 0 or min_stock_level < 0:
            raise ValueError(f"Stock values for {pid} cannot be negative.")

        records[pid] = {
            "product_id": pid,
            "product_name": str(item.get("product_name", pid)).strip() or pid,
            "current_stock": current_stock,
            "min_stock_level": min_stock_level,
            "updated_at": updated_at,
        }
        count += 1

    save_inventory_records(records)
    return count


def classify_stock_status(
    current_stock: int,
    predicted_demand: float,
    min_stock_level: int,
) -> dict:
    """
    Compare current stock with predicted demand and minimum stock level.

    Rules (intentionally simple and easy to understand):
      1. Restock Required:
         current_stock < predicted_demand  OR  current_stock < min_stock_level
      2. Low Stock:
         Not in shortfall, but current_stock is <= 120% of predicted demand
         OR <= 120% of minimum stock level (getting close to running out)
      3. Sufficient Stock:
         Comfortably above both predicted demand and minimum stock level.
    """
    demand_target = math.ceil(predicted_demand)
    base_target = max(demand_target, min_stock_level)
    buffered_target = max(math.ceil(predicted_demand * LOW_STOCK_BUFFER), math.ceil(min_stock_level * LOW_STOCK_BUFFER))

    if current_stock < predicted_demand or current_stock < min_stock_level:
        additional_qty = max(0, base_target - current_stock)
        return {
            "status": "Restock Required",
            "badge_class": "badge-soft-red",
            "row_class": "table-danger-subtle",
            "recommended_qty": additional_qty,
        }

    if current_stock <= (predicted_demand * LOW_STOCK_BUFFER) or current_stock <= (min_stock_level * LOW_STOCK_BUFFER):
        additional_qty = max(0, buffered_target - current_stock)
        return {
            "status": "Low Stock",
            "badge_class": "badge-soft-amber",
            "row_class": "",
            "recommended_qty": additional_qty,
        }

    return {
        "status": "Sufficient Stock",
        "badge_class": "badge-soft-green",
        "row_class": "",
        "recommended_qty": 0,
    }


def build_inventory_management_view(
    df,
    window: int = DEFAULT_WINDOW_SIZE,
    method: str = "WMA",
) -> dict:
    """
    Combine persisted local stock data with existing SMA/WMA next-week
    demand forecasts for every product in the active dataset.
    """
    selected_method = str(method).upper()
    if selected_method not in ("SMA", "WMA"):
        selected_method = "WMA"

    saved_records = load_inventory_records()
    products = get_product_list(df)

    rows = []
    sufficient_count = 0
    low_stock_count = 0
    restock_count = 0
    total_current_stock = 0
    total_recommended_order = 0

    for prod in products:
        pid = prod["product_id"]
        pname = prod["product_name"]

        # Reuse existing weekly aggregation & SMA/WMA forecasting unchanged
        weekly_series = get_product_weekly_series(df, pid)
        forecast = generate_product_forecast(weekly_series, window=window)

        sma_demand = forecast["next_sma"]
        wma_demand = forecast["next_wma"]
        selected_demand = wma_demand if selected_method == "WMA" else sma_demand

        if pid in saved_records:
            current_stock = int(saved_records[pid].get("current_stock", 0))
            min_stock_level = int(saved_records[pid].get("min_stock_level", 0))
            updated_at = saved_records[pid].get("updated_at", "")
            is_saved = True
        else:
            # Friendly starter defaults until the user enters real stock counts
            hist_avg = forecast["historical_avg"]
            current_stock = int(round(hist_avg))
            min_stock_level = max(1, int(round(hist_avg * 0.8)))
            updated_at = ""
            is_saved = False

        status_info = classify_stock_status(
            current_stock=current_stock,
            predicted_demand=selected_demand,
            min_stock_level=min_stock_level,
        )

        if status_info["status"] == "Sufficient Stock":
            sufficient_count += 1
        elif status_info["status"] == "Low Stock":
            low_stock_count += 1
        else:
            restock_count += 1

        total_current_stock += current_stock
        total_recommended_order += status_info["recommended_qty"]

        rows.append(
            {
                "product_id": pid,
                "product_name": pname,
                "current_stock": current_stock,
                "min_stock_level": min_stock_level,
                "sma_demand": sma_demand,
                "wma_demand": wma_demand,
                "predicted_demand": selected_demand,
                "next_week_date": forecast["next_week_date"],
                "status": status_info["status"],
                "badge_class": status_info["badge_class"],
                "recommended_qty": status_info["recommended_qty"],
                "is_saved": is_saved,
                "updated_at": updated_at,
            }
        )

    return {
        "rows": rows,
        "window": window,
        "method": selected_method,
        "storage_file": str(LOCAL_INVENTORY_FILE.name),
        "summary": {
            "total_products": len(rows),
            "sufficient_count": sufficient_count,
            "low_stock_count": low_stock_count,
            "restock_count": restock_count,
            "total_current_stock": total_current_stock,
            "total_recommended_order": total_recommended_order,
        },
        "chart": {
            "labels": [r["product_name"] for r in rows],
            "current_stock": [r["current_stock"] for r in rows],
            "predicted_demand": [r["predicted_demand"] for r in rows],
            "min_stock": [r["min_stock_level"] for r in rows],
        },
    }
