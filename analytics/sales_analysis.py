"""
analytics/sales_analysis.py
---------------------------
Data loading, CSV validation, cleaning, weekly aggregation, descriptive
statistics, and simple rule-based inventory insights using Pandas and NumPy.
"""

import math
import pandas as pd
import numpy as np

from config import (
    REQUIRED_COLUMNS,
    TREND_UP_THRESHOLD,
    TREND_DOWN_THRESHOLD,
    RESTOCK_GROWTH_THRESHOLD,
    SAFETY_STOCK_FACTOR,
    DEFAULT_WINDOW_SIZE,
)
from forecasting.moving_average import generate_product_forecast


def validate_and_clean_sales_data(source):
    """
    Read a CSV file (path or file-like object), validate required columns,
    clean missing values and duplicates, and return (clean_df, report).

    Raises ValueError with a friendly message if the CSV is invalid.
    """
    try:
        raw_df = pd.read_csv(source)
    except Exception as exc:
        raise ValueError(f"Could not read CSV file: {exc}") from exc

    if raw_df.empty:
        raise ValueError("The uploaded CSV file is empty.")

    # Clean whitespace around column names
    raw_df.columns = [str(col).strip() for col in raw_df.columns]

    # Check required columns
    missing_columns = [col for col in REQUIRED_COLUMNS if col not in raw_df.columns]
    if missing_columns:
        raise ValueError(
            "Missing required column(s): "
            + ", ".join(missing_columns)
            + ". Required columns are: "
            + ", ".join(REQUIRED_COLUMNS)
        )

    # Keep required columns first (preserve any extra columns after)
    extra_cols = [c for c in raw_df.columns if c not in REQUIRED_COLUMNS]
    df = raw_df[REQUIRED_COLUMNS + extra_cols].copy()

    rows_before = len(df)
    missing_before = {
        col: int(df[col].isna().sum()) for col in REQUIRED_COLUMNS
    }
    total_missing_before = sum(missing_before.values())

    # Remove exact duplicate rows
    duplicates_removed = int(df.duplicated().sum())
    df = df.drop_duplicates().copy()

    # Clean text columns
    df["Product_ID"] = df["Product_ID"].astype(str).str.strip()
    df.loc[df["Product_ID"].isin(["", "nan", "None"]), "Product_ID"] = np.nan

    df["Product_Name"] = df["Product_Name"].astype(str).str.strip()
    df.loc[df["Product_Name"].isin(["", "nan", "None"]), "Product_Name"] = np.nan

    # Drop rows without Product_ID (cannot analyze a sale without a product)
    df = df.dropna(subset=["Product_ID"]).copy()

    # Parse Date column cleanly
    df["Date"] = pd.to_datetime(df["Date"], errors="coerce")
    invalid_dates_dropped = int(df["Date"].isna().sum())
    df = df.dropna(subset=["Date"]).copy()

    if df.empty:
        raise ValueError(
            "No valid sales rows remained after validating dates and Product_ID."
        )

    # Fill missing Product_Name using known names for the same Product_ID
    name_map = (
        df.dropna(subset=["Product_Name"])
        .groupby("Product_ID")["Product_Name"]
        .first()
        .to_dict()
    )
    df["Product_Name"] = df["Product_Name"].fillna(df["Product_ID"].map(name_map))
    df["Product_Name"] = df["Product_Name"].fillna("Unknown Product")

    # Convert numeric columns safely
    for col in ["Quantity_Sold", "Unit_Price", "Total_Sales"]:
        df[col] = pd.to_numeric(df[col], errors="coerce")

    # Fill missing Unit_Price using product median, then overall median, then 0
    overall_price_median = float(df["Unit_Price"].median()) if df["Unit_Price"].notna().any() else 0.0
    product_price_medians = df.groupby("Product_ID")["Unit_Price"].transform("median")
    df["Unit_Price"] = df["Unit_Price"].fillna(product_price_medians).fillna(overall_price_median)
    df["Unit_Price"] = df["Unit_Price"].clip(lower=0).round(2)

    # Fill missing Quantity_Sold using product median (rounded), then overall median, then 0
    overall_qty_median = float(df["Quantity_Sold"].median()) if df["Quantity_Sold"].notna().any() else 0.0
    product_qty_medians = df.groupby("Product_ID")["Quantity_Sold"].transform("median")
    df["Quantity_Sold"] = (
        df["Quantity_Sold"]
        .fillna(product_qty_medians)
        .fillna(overall_qty_median)
        .clip(lower=0)
        .round(0)
        .astype(int)
    )

    # Recalculate missing Total_Sales as Quantity_Sold * Unit_Price
    calculated_total = (df["Quantity_Sold"] * df["Unit_Price"]).round(2)
    df["Total_Sales"] = df["Total_Sales"].fillna(calculated_total).clip(lower=0).round(2)

    # Sort chronologically
    df = df.sort_values(["Date", "Product_ID"]).reset_index(drop=True)

    # Create Monday-anchored Week_Start column for consistent weekly aggregation
    df["Week_Start"] = df["Date"] - pd.to_timedelta(df["Date"].dt.weekday, unit="D")
    df["Week_Start"] = df["Week_Start"].dt.normalize()
    df["Week_Label"] = df["Week_Start"].dt.strftime("%b %d")

    rows_after = len(df)
    total_missing_after = int(df[REQUIRED_COLUMNS].isna().sum().sum())

    report = {
        "rows_before": rows_before,
        "rows_after": rows_after,
        "duplicates_removed": duplicates_removed,
        "invalid_dates_dropped": invalid_dates_dropped,
        "total_missing_before": total_missing_before,
        "total_missing_after": total_missing_after,
        "missing_by_column": missing_before,
        "num_products": int(df["Product_ID"].nunique()),
        "num_weeks": int(df["Week_Start"].nunique()),
        "date_min": df["Date"].min().strftime("%Y-%m-%d"),
        "date_max": df["Date"].max().strftime("%Y-%m-%d"),
        "columns": REQUIRED_COLUMNS + extra_cols,
        "total_sales": round(float(df["Total_Sales"].sum()), 2),
        "total_units": int(df["Quantity_Sold"].sum()),
    }

    return df, report


def get_product_list(df: pd.DataFrame) -> list:
    """Return sorted list of {'product_id', 'product_name'} dicts."""
    products = (
        df.groupby("Product_ID", as_index=False)["Product_Name"]
        .first()
        .sort_values("Product_ID")
    )
    return [
        {"product_id": row["Product_ID"], "product_name": row["Product_Name"]}
        for _, row in products.iterrows()
    ]


def get_weekly_totals(df: pd.DataFrame) -> pd.DataFrame:
    """Aggregate total quantity sold and total sales across all products by week."""
    weekly = (
        df.groupby(["Week_Start", "Week_Label"], as_index=False)
        .agg(
            Quantity_Sold=("Quantity_Sold", "sum"),
            Total_Sales=("Total_Sales", "sum"),
            Transactions=("Product_ID", "count"),
        )
        .sort_values("Week_Start")
        .reset_index(drop=True)
    )
    weekly["Total_Sales"] = weekly["Total_Sales"].round(2)
    return weekly


def get_product_weekly_series(df: pd.DataFrame, product_id: str) -> pd.DataFrame:
    """
    Build a continuous weekly sales time series for a single product.
    Missing weeks inside the dataset's overall date span are filled with 0
    so that moving-average windows represent consecutive weeks.
    """
    all_weeks = pd.date_range(
        start=df["Week_Start"].min(),
        end=df["Week_Start"].max(),
        freq="7D",
    )
    product_df = df[df["Product_ID"] == product_id]
    if product_df.empty:
        raise ValueError(f"Product ID '{product_id}' was not found in the dataset.")

    grouped = (
        product_df.groupby("Week_Start", as_index=False)
        .agg(
            Quantity_Sold=("Quantity_Sold", "sum"),
            Total_Sales=("Total_Sales", "sum"),
        )
    )

    scaffold = pd.DataFrame({"Week_Start": all_weeks})
    merged = scaffold.merge(grouped, on="Week_Start", how="left")
    merged["Quantity_Sold"] = merged["Quantity_Sold"].fillna(0).astype(int)
    merged["Total_Sales"] = merged["Total_Sales"].fillna(0.0).round(2)
    merged["Week_Label"] = merged["Week_Start"].dt.strftime("%b %d")
    return merged


def get_product_summary(df: pd.DataFrame) -> list:
    """Calculate product-wise sales, quantity, and weekly demand statistics."""
    num_weeks = max(1, int(df["Week_Start"].nunique()))
    summaries = []

    for prod in get_product_list(df):
        pid = prod["product_id"]
        pname = prod["product_name"]
        pdf = df[df["Product_ID"] == pid]
        weekly = get_product_weekly_series(df, pid)

        total_qty = int(pdf["Quantity_Sold"].sum())
        total_sales = round(float(pdf["Total_Sales"].sum()), 2)
        avg_price = round(float(pdf["Unit_Price"].mean()), 2)
        avg_weekly_qty = round(float(weekly["Quantity_Sold"].mean()), 2)
        avg_weekly_sales = round(float(weekly["Total_Sales"].mean()), 2)
        min_weekly_qty = int(weekly["Quantity_Sold"].min())
        max_weekly_qty = int(weekly["Quantity_Sold"].max())
        std_weekly_qty = round(float(weekly["Quantity_Sold"].std(ddof=0)), 2)

        summaries.append(
            {
                "product_id": pid,
                "product_name": pname,
                "total_qty": total_qty,
                "total_sales": total_sales,
                "avg_unit_price": avg_price,
                "avg_weekly_qty": avg_weekly_qty,
                "avg_weekly_sales": avg_weekly_sales,
                "min_weekly_qty": min_weekly_qty,
                "max_weekly_qty": max_weekly_qty,
                "std_weekly_qty": std_weekly_qty,
                "weeks_observed": num_weeks,
            }
        )

    summaries.sort(key=lambda item: item["total_sales"], reverse=True)
    return summaries


def get_descriptive_statistics(df: pd.DataFrame) -> list:
    """Compute basic descriptive statistics using Pandas for core numeric columns."""
    weekly_totals = get_weekly_totals(df)
    columns_to_describe = [
        ("Quantity Sold (per record)", df["Quantity_Sold"]),
        ("Unit Price ($)", df["Unit_Price"]),
        ("Total Sales ($ per record)", df["Total_Sales"]),
        ("Weekly Total Quantity (store)", weekly_totals["Quantity_Sold"]),
        ("Weekly Total Sales ($ store)", weekly_totals["Total_Sales"]),
    ]

    stats_rows = []
    for label, series in columns_to_describe:
        s = pd.to_numeric(series, errors="coerce").dropna()
        if s.empty:
            continue
        stats_rows.append(
            {
                "metric": label,
                "count": int(s.count()),
                "mean": round(float(s.mean()), 2),
                "median": round(float(s.median()), 2),
                "std": round(float(s.std(ddof=0)), 2),
                "min": round(float(s.min()), 2),
                "q25": round(float(s.quantile(0.25)), 2),
                "q75": round(float(s.quantile(0.75)), 2),
                "max": round(float(s.max()), 2),
            }
        )
    return stats_rows


def get_inventory_insights(df: pd.DataFrame, window: int = DEFAULT_WINDOW_SIZE) -> dict:
    """
    Generate simple, explainable inventory insights from moving-average forecasts.

    Rules used (kept intentionally simple for clarity):
    - Compare WMA next-week predicted demand vs historical weekly average.
    - Change > +5%  -> Increasing demand
    - Change < -5%  -> Decreasing demand
    - Otherwise     -> Stable demand
    - Restock flag  -> True if predicted demand is > 8% above historical weekly
                       average OR if last week's actual demand surged > 15% above
                       the historical average with a non-decreasing forecast.
    - Suggested stock target -> ceil(predicted_demand * SAFETY_STOCK_FACTOR)
    """
    items = []
    increasing_count = 0
    decreasing_count = 0
    stable_count = 0
    restock_count = 0

    for prod in get_product_list(df):
        pid = prod["product_id"]
        pname = prod["product_name"]
        weekly = get_product_weekly_series(df, pid)
        forecast = generate_product_forecast(weekly, window=window)

        hist_avg = forecast["historical_avg"]
        last_actual = forecast["last_week_actual"]
        pred_sma = forecast["next_sma"]
        pred_wma = forecast["next_wma"]
        predicted_demand = pred_wma  # WMA reacts faster to recent demand shifts

        if hist_avg > 0:
            pct_change = (predicted_demand - hist_avg) / hist_avg
            recent_spike = (last_actual - hist_avg) / hist_avg
        else:
            pct_change = 0.0
            recent_spike = 0.0

        pct_change_display = round(pct_change * 100.0, 1)

        if pct_change > TREND_UP_THRESHOLD:
            trend = "Increasing"
            trend_badge = "success"
            increasing_count += 1
        elif pct_change < TREND_DOWN_THRESHOLD:
            trend = "Decreasing"
            trend_badge = "warning"
            decreasing_count += 1
        else:
            trend = "Stable"
            trend_badge = "secondary"
            stable_count += 1

        needs_restock = (pct_change > RESTOCK_GROWTH_THRESHOLD) or (
            recent_spike > 0.15 and pct_change >= 0
        )

        recommended_stock = int(math.ceil(predicted_demand * SAFETY_STOCK_FACTOR))

        if needs_restock:
            restock_count += 1
            status = "Restock Needed"
            status_badge = "danger"
            recommendation = (
                f"Increase order quantity to about {recommended_stock} units "
                f"(predicted {predicted_demand:.1f} + 20% safety buffer)."
            )
        elif trend == "Decreasing":
            status = "Monitor / Reduce Order"
            status_badge = "warning"
            recommendation = (
                f"Hold lower stock near {recommended_stock} units to avoid overstocking "
                f"as demand is {abs(pct_change_display):.1f}% below average."
            )
        else:
            status = "Normal Stock"
            status_badge = "success"
            recommendation = (
                f"Maintain steady stock of about {recommended_stock} units for next week."
            )

        items.append(
            {
                "product_id": pid,
                "product_name": pname,
                "historical_avg": hist_avg,
                "last_week_actual": last_actual,
                "predicted_sma": pred_sma,
                "predicted_wma": pred_wma,
                "pct_change": pct_change_display,
                "trend": trend,
                "trend_badge": trend_badge,
                "needs_restock": needs_restock,
                "status": status,
                "status_badge": status_badge,
                "recommended_stock": recommended_stock,
                "recommendation": recommendation,
            }
        )

    # Show restock-needed items first, then highest growth
    items.sort(key=lambda x: (not x["needs_restock"], -x["pct_change"]))

    return {
        "items": items,
        "window": window,
        "summary": {
            "total_products": len(items),
            "increasing_count": increasing_count,
            "decreasing_count": decreasing_count,
            "stable_count": stable_count,
            "restock_count": restock_count,
        },
        "increasing_items": [i for i in items if i["trend"] == "Increasing"],
        "decreasing_items": [i for i in items if i["trend"] == "Decreasing"],
        "restock_items": [i for i in items if i["needs_restock"]],
    }


def get_dashboard_kpis(df: pd.DataFrame, window: int = DEFAULT_WINDOW_SIZE) -> dict:
    """Compute top-level KPI metrics and chart series for the Dashboard."""
    weekly = get_weekly_totals(df)
    product_summary = get_product_summary(df)
    inventory = get_inventory_insights(df, window=window)

    total_products = int(df["Product_ID"].nunique())
    total_sales = round(float(df["Total_Sales"].sum()), 2)
    avg_weekly_sales = round(float(weekly["Total_Sales"].mean()), 2) if not weekly.empty else 0.0
    total_units = int(df["Quantity_Sold"].sum())
    restock_needed = inventory["summary"]["restock_count"]

    return {
        "total_products": total_products,
        "total_sales": total_sales,
        "avg_weekly_sales": avg_weekly_sales,
        "total_units": total_units,
        "restock_needed": restock_needed,
        "num_weeks": int(len(weekly)),
        "weekly_chart": {
            "labels": weekly["Week_Label"].tolist(),
            "sales": weekly["Total_Sales"].tolist(),
            "quantities": weekly["Quantity_Sold"].tolist(),
        },
        "top_products": product_summary[:5],
        "restock_alerts": inventory["restock_items"][:5],
    }
