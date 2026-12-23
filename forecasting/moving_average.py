"""
forecasting/moving_average.py
-----------------------------
Simple, beginner-friendly statistical forecasting using:
  1. Simple Moving Average (SMA)
  2. Weighted Moving Average (WMA)

Accuracy metrics:
  1. Mean Absolute Error (MAE)
  2. Mean Absolute Percentage Error (MAPE)

No machine learning or deep learning is used here — only transparent,
explainable moving-average calculations.
"""

from datetime import timedelta
import numpy as np
import pandas as pd


def simple_moving_average(values, window: int) -> float:
    """
    Calculate the Simple Moving Average (SMA) of the last `window` values.

    Formula:
        SMA = (y_{t-n} + ... + y_{t-2} + y_{t-1}) / n

    Every week inside the window has equal weight.
    """
    if window < 1:
        raise ValueError("Window size must be at least 1.")
    if len(values) < window:
        raise ValueError(
            f"Need at least {window} weeks of data for a {window}-week SMA, "
            f"but only got {len(values)}."
        )

    recent_values = np.array(values[-window:], dtype=float)
    return round(float(np.mean(recent_values)), 2)


def get_wma_weights(window: int) -> list:
    """
    Return default linear weights for Weighted Moving Average.
    Example for window=3: [1, 2, 3]  -> oldest gets weight 1, newest gets weight 3.
    """
    if window < 1:
        raise ValueError("Window size must be at least 1.")
    return list(range(1, window + 1))


def weighted_moving_average(values, window: int, weights=None) -> float:
    """
    Calculate the Weighted Moving Average (WMA) of the last `window` values.

    Formula:
        WMA = sum(w_i * y_i) / sum(w_i)

    More recent weeks receive higher weights so the forecast reacts faster
    to recent changes in demand.
    """
    if window < 1:
        raise ValueError("Window size must be at least 1.")
    if len(values) < window:
        raise ValueError(
            f"Need at least {window} weeks of data for a {window}-week WMA, "
            f"but only got {len(values)}."
        )

    if weights is None:
        weights = get_wma_weights(window)

    if len(weights) != window:
        raise ValueError("Length of weights must match the window size.")

    recent_values = np.array(values[-window:], dtype=float)
    weight_array = np.array(weights, dtype=float)

    weighted_sum = np.sum(recent_values * weight_array)
    total_weight = np.sum(weight_array)

    return round(float(weighted_sum / total_weight), 2)


def calculate_mae(actual_values, predicted_values) -> float:
    """
    Calculate Mean Absolute Error (MAE).

    Formula:
        MAE = average(|Actual - Predicted|)

    Meaning: On average, how many units off was our forecast?
    Lower MAE means more accurate forecasts.
    """
    pairs = [
        (float(a), float(p))
        for a, p in zip(actual_values, predicted_values)
        if a is not None and p is not None
    ]
    if not pairs:
        return 0.0

    errors = [abs(a - p) for a, p in pairs]
    return round(float(np.mean(errors)), 2)


def calculate_mape(actual_values, predicted_values) -> float:
    """
    Calculate Mean Absolute Percentage Error (MAPE) as a percentage.

    Formula:
        MAPE = average(|Actual - Predicted| / Actual) * 100

    Rows where Actual == 0 are skipped to avoid division by zero.
    Lower MAPE means more accurate forecasts.
    """
    pct_errors = []
    for a, p in zip(actual_values, predicted_values):
        if a is None or p is None:
            continue
        actual_num = float(a)
        pred_num = float(p)
        if actual_num == 0:
            continue
        pct_errors.append(abs(actual_num - pred_num) / abs(actual_num) * 100.0)

    if not pct_errors:
        return 0.0

    return round(float(np.mean(pct_errors)), 2)


def describe_mape(mape: float) -> dict:
    """Return a simple student-friendly interpretation badge for a MAPE value."""
    if mape <= 10:
        return {"label": "Excellent Accuracy", "color": "success"}
    if mape <= 20:
        return {"label": "Good Accuracy", "color": "primary"}
    if mape <= 35:
        return {"label": "Fair Accuracy", "color": "warning"}
    return {"label": "Needs Attention", "color": "danger"}


def generate_product_forecast(weekly_df: pd.DataFrame, window: int = 3) -> dict:
    """
    Generate historical one-step-ahead SMA & WMA predictions, next-week
    forecasts, and MAE/MAPE accuracy metrics for one product's weekly data.

    Parameters
    ----------
    weekly_df : pd.DataFrame
        Must contain columns: ['Week_Start', 'Week_Label', 'Quantity_Sold']
        sorted chronologically by 'Week_Start'.
    window : int
        Number of previous weeks used for the moving average.

    Returns
    -------
    dict with chart series, next-week forecasts, error rows, and metrics.
    """
    df = weekly_df.sort_values("Week_Start").reset_index(drop=True)
    quantities = [float(q) for q in df["Quantity_Sold"].tolist()]
    week_starts = df["Week_Start"].tolist()
    week_labels = df["Week_Label"].tolist()

    if len(quantities) == 0:
        raise ValueError("No weekly sales data available for this product.")

    # Ensure window is valid for the available data length (keep at least 1 backtest row)
    max_usable_window = max(1, len(quantities) - 1)
    effective_window = min(max(int(window), 1), max_usable_window)
    weights = get_wma_weights(effective_window)
    total_weight = sum(weights)

    sma_series = []
    wma_series = []
    error_rows = []

    # Backtest: predict each week using ONLY the previous `effective_window` weeks
    for i in range(len(quantities)):
        if i < effective_window:
            # Not enough prior history yet to compute a moving average
            sma_series.append(None)
            wma_series.append(None)
            continue

        history_slice = quantities[i - effective_window : i]
        sma_pred = simple_moving_average(history_slice, effective_window)
        wma_pred = weighted_moving_average(history_slice, effective_window, weights)

        sma_series.append(sma_pred)
        wma_series.append(wma_pred)

        actual = quantities[i]
        sma_abs_err = round(abs(actual - sma_pred), 2)
        wma_abs_err = round(abs(actual - wma_pred), 2)
        sma_pct_err = round((sma_abs_err / actual * 100.0), 2) if actual > 0 else 0.0
        wma_pct_err = round((wma_abs_err / actual * 100.0), 2) if actual > 0 else 0.0

        error_rows.append(
            {
                "week_label": week_labels[i],
                "actual": round(actual, 2),
                "sma_predicted": sma_pred,
                "sma_abs_error": sma_abs_err,
                "sma_pct_error": sma_pct_err,
                "wma_predicted": wma_pred,
                "wma_abs_error": wma_abs_err,
                "wma_pct_error": wma_pct_err,
            }
        )

    # Next-week forecast using the most recent `effective_window` weeks
    next_sma = simple_moving_average(quantities, effective_window)
    next_wma = weighted_moving_average(quantities, effective_window, weights)

    last_week_start = pd.to_datetime(week_starts[-1])
    next_week_start = last_week_start + timedelta(days=7)
    next_week_date = next_week_start.strftime("%Y-%m-%d")
    next_week_label = f"{next_week_start.strftime('%b %d')} (Next)"

    # Build step-by-step readable formulas for educational display
    recent_slice = [round(v, 2) for v in quantities[-effective_window:]]
    sma_formula_text = (
        f"({' + '.join(str(int(v) if float(v).is_integer() else v) for v in recent_slice)}) "
        f"/ {effective_window} = {next_sma}"
    )
    wma_terms = [
        f"{w}×{int(v) if float(v).is_integer() else v}"
        for w, v in zip(weights, recent_slice)
    ]
    wma_formula_text = f"({' + '.join(wma_terms)}) / {total_weight} = {next_wma}"

    # Calculate accuracy metrics on the backtested weeks
    actual_bt = [r["actual"] for r in error_rows]
    sma_bt = [r["sma_predicted"] for r in error_rows]
    wma_bt = [r["wma_predicted"] for r in error_rows]

    sma_mae = calculate_mae(actual_bt, sma_bt)
    sma_mape = calculate_mape(actual_bt, sma_bt)
    wma_mae = calculate_mae(actual_bt, wma_bt)
    wma_mape = calculate_mape(actual_bt, wma_bt)

    better_method = "WMA" if wma_mape <= sma_mape else "SMA"

    # Build combined weekly history rows for the forecasting table
    history_rows = []
    for i in range(len(quantities)):
        history_rows.append(
            {
                "week_date": pd.to_datetime(week_starts[i]).strftime("%Y-%m-%d"),
                "week_label": week_labels[i],
                "actual": round(quantities[i], 2),
                "sma": sma_series[i],
                "wma": wma_series[i],
            }
        )

    # Chart labels include the upcoming forecast week at the end
    chart_labels = week_labels + [next_week_label]
    chart_actual = [round(q, 2) for q in quantities] + [None]
    chart_sma = sma_series + [next_sma]
    chart_wma = wma_series + [next_wma]

    return {
        "requested_window": int(window),
        "effective_window": effective_window,
        "weights": weights,
        "total_weight": total_weight,
        "weeks_count": len(quantities),
        "recent_values": recent_slice,
        "next_week_date": next_week_date,
        "next_week_label": next_week_label,
        "next_sma": next_sma,
        "next_wma": next_wma,
        "sma_formula": sma_formula_text,
        "wma_formula": wma_formula_text,
        "historical_avg": round(float(np.mean(quantities)), 2),
        "last_week_actual": round(quantities[-1], 2),
        "metrics": {
            "sma_mae": sma_mae,
            "sma_mape": sma_mape,
            "sma_rating": describe_mape(sma_mape),
            "wma_mae": wma_mae,
            "wma_mape": wma_mape,
            "wma_rating": describe_mape(wma_mape),
            "better_method": better_method,
            "observations_evaluated": len(error_rows),
        },
        "history_rows": history_rows,
        "error_rows": error_rows,
        "chart": {
            "labels": chart_labels,
            "actual": chart_actual,
            "sma": chart_sma,
            "wma": chart_wma,
        },
    }
