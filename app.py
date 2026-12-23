"""
app.py
------
Main Flask application for the Retail Sales Analytics &
Moving-Average Demand Forecasting Platform.

Run locally with:
    python app.py

Then open http://127.0.0.1:5000 in your browser.
"""

from pathlib import Path
from flask import (
    Flask,
    flash,
    redirect,
    render_template,
    request,
    send_file,
    session,
    url_for,
)
from werkzeug.utils import secure_filename

import config
from analytics.sales_analysis import (
    get_dashboard_kpis,
    get_descriptive_statistics,
    get_inventory_insights,
    get_product_list,
    get_product_summary,
    get_product_weekly_series,
    get_weekly_totals,
    validate_and_clean_sales_data,
)
from forecasting.moving_average import generate_product_forecast
from aws.s3_storage import list_stored_csv_files, upload_csv_to_storage
from aws.dynamodb_storage import list_forecasts, save_forecast
from inventory.inventory_manager import (
    build_inventory_management_view,
    bulk_update_stock,
    update_product_stock,
)

app = Flask(__name__)
app.config["SECRET_KEY"] = config.SECRET_KEY
app.config["MAX_CONTENT_LENGTH"] = config.MAX_CONTENT_LENGTH


# ---------------------------------------------------------------------------
# Helper functions
# ---------------------------------------------------------------------------

def allowed_file(filename: str) -> bool:
    """Return True if the filename has a .csv extension."""
    return (
        "." in filename
        and filename.rsplit(".", 1)[1].lower() in config.ALLOWED_EXTENSIONS
    )


def get_active_dataset():
    """
    Load the currently selected dataset (user upload if present and valid,
    otherwise the built-in sample dataset).

    Returns (clean_df, report_dict, source_label, is_sample).
    """
    uploaded_name = session.get("uploaded_filename")
    if uploaded_name:
        uploaded_path = config.UPLOAD_DIR / uploaded_name
        if uploaded_path.exists():
            try:
                df, report = validate_and_clean_sales_data(uploaded_path)
                return df, report, uploaded_name, False
            except ValueError:
                # If the stored file somehow became invalid, fall back safely
                session.pop("uploaded_filename", None)

    df, report = validate_and_clean_sales_data(config.SAMPLE_DATA_PATH)
    return df, report, "sample_sales.csv (Sample Data)", True


def parse_window_param(raw_value, max_allowed: int = config.MAX_WINDOW_SIZE) -> int:
    """Safely parse the moving-average window size from query/form args."""
    try:
        window = int(raw_value)
    except (TypeError, ValueError):
        return config.DEFAULT_WINDOW_SIZE
    return max(config.MIN_WINDOW_SIZE, min(window, max_allowed))


@app.context_processor
def inject_global_context():
    """Make dataset name and storage mode available in every template sidebar."""
    uploaded_name = session.get("uploaded_filename")
    active_file = uploaded_name if uploaded_name else "sample_sales.csv"
    is_sample = not bool(uploaded_name)
    return {
        "active_dataset_name": active_file,
        "is_sample_dataset": is_sample,
        "storage_mode": "aws" if config.is_aws_mode() else "local",
    }


@app.errorhandler(413)
def file_too_large(error):
    flash("File is too large. Please upload a CSV file smaller than 5 MB.", "danger")
    return redirect(url_for("upload_dataset"))


# ---------------------------------------------------------------------------
# Module 1: Dashboard
# ---------------------------------------------------------------------------

@app.route("/")
def dashboard():
    df, report, source_label, is_sample = get_active_dataset()
    kpis = get_dashboard_kpis(df, window=config.DEFAULT_WINDOW_SIZE)
    recent_forecasts = list_forecasts(limit=5).get("forecasts", [])

    return render_template(
        "dashboard.html",
        active_page="dashboard",
        kpis=kpis,
        report=report,
        source_label=source_label,
        is_sample=is_sample,
        recent_forecasts=recent_forecasts,
    )


# ---------------------------------------------------------------------------
# Module 2: Upload Sales Dataset
# ---------------------------------------------------------------------------

@app.route("/upload", methods=["GET", "POST"])
def upload_dataset():
    if request.method == "POST":
        if "sales_file" not in request.files:
            flash("No file field was included in the request.", "danger")
            return redirect(url_for("upload_dataset"))

        file = request.files["sales_file"]
        if not file or file.filename == "":
            flash("Please choose a CSV file before clicking Upload.", "warning")
            return redirect(url_for("upload_dataset"))

        if not allowed_file(file.filename):
            flash("Invalid file type. Only .csv files are allowed.", "danger")
            return redirect(url_for("upload_dataset"))

        filename = secure_filename(file.filename)
        if not filename:
            flash("Invalid filename. Please rename your file and try again.", "danger")
            return redirect(url_for("upload_dataset"))

        save_path = config.UPLOAD_DIR / filename
        file.save(save_path)

        # Validate & clean the uploaded CSV with Pandas
        try:
            _, report = validate_and_clean_sales_data(save_path)
        except ValueError as exc:
            # Remove invalid file so uploads folder stays clean
            save_path.unlink(missing_ok=True)
            flash(f"CSV Validation Error: {exc}", "danger")
            return redirect(url_for("upload_dataset"))

        session["uploaded_filename"] = filename

        # Store copy/metadata in S3 (or Local Mock S3)
        s3_result = upload_csv_to_storage(str(save_path), filename)
        if s3_result["success"]:
            flash(
                f"Uploaded '{filename}' successfully ({report['rows_after']} clean rows). "
                f"{s3_result['message']}",
                "success",
            )
        else:
            flash(
                f"Dataset loaded locally ({report['rows_after']} clean rows), "
                f"but storage upload reported: {s3_result['message']}",
                "warning",
            )

        return redirect(url_for("upload_dataset"))

    df, report, source_label, is_sample = get_active_dataset()

    # Format preview rows nicely for HTML table
    preview_df = df[config.REQUIRED_COLUMNS].head(15).copy()
    preview_df["Date"] = preview_df["Date"].dt.strftime("%Y-%m-%d")
    preview_rows = preview_df.to_dict(orient="records")

    return render_template(
        "upload.html",
        active_page="upload",
        report=report,
        source_label=source_label,
        is_sample=is_sample,
        required_columns=config.REQUIRED_COLUMNS,
        preview_rows=preview_rows,
    )


@app.route("/upload/reset", methods=["POST"])
def reset_to_sample():
    """Switch back to the built-in sample dataset."""
    session.pop("uploaded_filename", None)
    flash("Switched back to the default sample dataset (sample_sales.csv).", "info")
    return redirect(url_for("upload_dataset"))


@app.route("/download/sample")
def download_sample():
    """Allow students to download the sample CSV template."""
    return send_file(
        config.SAMPLE_DATA_PATH,
        mimetype="text/csv",
        as_attachment=True,
        download_name="sample_sales.csv",
    )


# ---------------------------------------------------------------------------
# Module 3: Sales Analytics
# ---------------------------------------------------------------------------

@app.route("/analytics")
def sales_analytics():
    df, report, source_label, is_sample = get_active_dataset()
    product_summary = get_product_summary(df)
    weekly_totals = get_weekly_totals(df)
    descriptive_stats = get_descriptive_statistics(df)

    product_chart = {
        "labels": [p["product_name"] for p in product_summary],
        "sales": [p["total_sales"] for p in product_summary],
        "quantities": [p["total_qty"] for p in product_summary],
    }
    weekly_chart = {
        "labels": weekly_totals["Week_Label"].tolist(),
        "sales": weekly_totals["Total_Sales"].tolist(),
        "quantities": weekly_totals["Quantity_Sold"].tolist(),
    }

    return render_template(
        "analytics.html",
        active_page="analytics",
        report=report,
        source_label=source_label,
        is_sample=is_sample,
        product_summary=product_summary,
        weekly_rows=weekly_totals.to_dict(orient="records"),
        descriptive_stats=descriptive_stats,
        product_chart=product_chart,
        weekly_chart=weekly_chart,
    )


# ---------------------------------------------------------------------------
# Module 4: Demand Forecasting
# ---------------------------------------------------------------------------

@app.route("/forecasting")
def forecasting():
    df, report, source_label, is_sample = get_active_dataset()
    products = get_product_list(df)

    selected_product_id = request.args.get("product_id") or products[0]["product_id"]
    # Verify product exists in current dataset
    valid_ids = {p["product_id"]: p["product_name"] for p in products}
    if selected_product_id not in valid_ids:
        selected_product_id = products[0]["product_id"]

    selected_product_name = valid_ids[selected_product_id]
    window = parse_window_param(request.args.get("window", config.DEFAULT_WINDOW_SIZE))

    weekly_series = get_product_weekly_series(df, selected_product_id)
    result = generate_product_forecast(weekly_series, window=window)

    window_options = list(range(config.MIN_WINDOW_SIZE, config.MAX_WINDOW_SIZE + 1))

    return render_template(
        "forecasting.html",
        active_page="forecasting",
        source_label=source_label,
        products=products,
        selected_product_id=selected_product_id,
        selected_product_name=selected_product_name,
        window=window,
        window_options=window_options,
        result=result,
    )


@app.route("/forecasting/save", methods=["POST"])
def save_forecast_route():
    """Save the displayed SMA or WMA forecast to DynamoDB / Lambda (or Local Mock)."""
    product_id = request.form.get("product_id", "").strip()
    product_name = request.form.get("product_name", "").strip()
    forecast_date = request.form.get("forecast_date", "").strip()
    method = request.form.get("forecast_method", "WMA").strip().upper()
    window = parse_window_param(request.form.get("window", config.DEFAULT_WINDOW_SIZE))

    try:
        predicted_qty = float(request.form.get("predicted_quantity", 0))
    except (TypeError, ValueError):
        flash("Invalid predicted quantity value.", "danger")
        return redirect(url_for("forecasting", product_id=product_id, window=window))

    if not product_id or not forecast_date:
        flash("Missing forecast information. Please generate a forecast first.", "danger")
        return redirect(url_for("forecasting"))

    save_result = save_forecast(
        product_id=product_id,
        product_name=product_name or product_id,
        forecast_date=forecast_date,
        forecast_method=method,
        predicted_quantity=predicted_qty,
        window_size=window,
    )

    flash(save_result["message"], "success" if save_result["success"] else "danger")
    return redirect(url_for("forecasting", product_id=product_id, window=window))


# ---------------------------------------------------------------------------
# Module 5: Forecast Accuracy
# ---------------------------------------------------------------------------

@app.route("/accuracy")
def forecast_accuracy():
    df, report, source_label, is_sample = get_active_dataset()
    products = get_product_list(df)

    selected_product_id = request.args.get("product_id") or products[0]["product_id"]
    valid_ids = {p["product_id"]: p["product_name"] for p in products}
    if selected_product_id not in valid_ids:
        selected_product_id = products[0]["product_id"]

    selected_product_name = valid_ids[selected_product_id]
    window = parse_window_param(request.args.get("window", config.DEFAULT_WINDOW_SIZE))

    weekly_series = get_product_weekly_series(df, selected_product_id)
    result = generate_product_forecast(weekly_series, window=window)

    # Also compute a compact accuracy summary across ALL products for comparison
    all_products_accuracy = []
    for prod in products:
        pw = get_product_weekly_series(df, prod["product_id"])
        pf = generate_product_forecast(pw, window=window)
        all_products_accuracy.append(
            {
                "product_id": prod["product_id"],
                "product_name": prod["product_name"],
                "sma_mae": pf["metrics"]["sma_mae"],
                "sma_mape": pf["metrics"]["sma_mape"],
                "wma_mae": pf["metrics"]["wma_mae"],
                "wma_mape": pf["metrics"]["wma_mape"],
                "better_method": pf["metrics"]["better_method"],
            }
        )

    window_options = list(range(config.MIN_WINDOW_SIZE, config.MAX_WINDOW_SIZE + 1))

    return render_template(
        "accuracy.html",
        active_page="accuracy",
        source_label=source_label,
        products=products,
        selected_product_id=selected_product_id,
        selected_product_name=selected_product_name,
        window=window,
        window_options=window_options,
        result=result,
        all_products_accuracy=all_products_accuracy,
    )


# ---------------------------------------------------------------------------
# Module 5b: Actual vs Predicted Sales Comparison
# ---------------------------------------------------------------------------

@app.route("/forecast-comparison")
def forecast_comparison():
    df, report, source_label, is_sample = get_active_dataset()
    products = get_product_list(df)

    selected_product_id = request.args.get("product_id") or products[0]["product_id"]
    valid_ids = {p["product_id"]: p["product_name"] for p in products}
    if selected_product_id not in valid_ids:
        selected_product_id = products[0]["product_id"]

    selected_product_name = valid_ids[selected_product_id]
    window = parse_window_param(request.args.get("window", config.DEFAULT_WINDOW_SIZE))

    # Reuse existing weekly series and moving-average calculations unchanged
    weekly_series = get_product_weekly_series(df, selected_product_id)
    result = generate_product_forecast(weekly_series, window=window)

    # Use ONLY historical one-step-ahead weeks (`error_rows`) so actual,
    # SMA, and WMA share matching weeks and next week's forecast is excluded.
    comparison_rows = []
    zero_actual_count = 0
    for row in result["error_rows"]:
        actual_val = row["actual"]
        is_zero = actual_val == 0
        if is_zero:
            zero_actual_count += 1

        if row["wma_abs_error"] < row["sma_abs_error"]:
            closer_method = "WMA"
        elif row["sma_abs_error"] < row["wma_abs_error"]:
            closer_method = "SMA"
        else:
            closer_method = "Tie"

        comparison_rows.append(
            {
                "week_label": row["week_label"],
                "actual": actual_val,
                "sma_predicted": row["sma_predicted"],
                "sma_abs_error": row["sma_abs_error"],
                "sma_pct_error": None if is_zero else row["sma_pct_error"],
                "wma_predicted": row["wma_predicted"],
                "wma_abs_error": row["wma_abs_error"],
                "wma_pct_error": None if is_zero else row["wma_pct_error"],
                "closer_method": closer_method,
            }
        )

    # Determine which method performed better by comparing MAE (lower is better)
    sma_mae = result["metrics"]["sma_mae"]
    wma_mae = result["metrics"]["wma_mae"]
    if wma_mae < sma_mae:
        better_by_mae = "WMA"
        diff = round(sma_mae - wma_mae, 2)
        performance_note = f"Lower MAE by {diff} units/week"
    elif sma_mae < wma_mae:
        better_by_mae = "SMA"
        diff = round(wma_mae - sma_mae, 2)
        performance_note = f"Lower MAE by {diff} units/week"
    else:
        better_by_mae = "Tie"
        performance_note = "Both methods achieved identical MAE"

    # Chart series aligned strictly to the matched historical weeks
    comparison_chart = {
        "labels": [r["week_label"] for r in comparison_rows],
        "actual": [r["actual"] for r in comparison_rows],
        "sma": [r["sma_predicted"] for r in comparison_rows],
        "wma": [r["wma_predicted"] for r in comparison_rows],
    }

    window_options = list(range(config.MIN_WINDOW_SIZE, config.MAX_WINDOW_SIZE + 1))

    return render_template(
        "forecast_comparison.html",
        active_page="forecast_comparison",
        source_label=source_label,
        products=products,
        selected_product_id=selected_product_id,
        selected_product_name=selected_product_name,
        window=window,
        window_options=window_options,
        result=result,
        comparison_rows=comparison_rows,
        comparison_chart=comparison_chart,
        zero_actual_count=zero_actual_count,
        better_by_mae=better_by_mae,
        performance_note=performance_note,
    )


# ---------------------------------------------------------------------------
# Module 6: Inventory Insights
# ---------------------------------------------------------------------------

@app.route("/inventory")
def inventory_insights():
    df, report, source_label, is_sample = get_active_dataset()
    window = parse_window_param(request.args.get("window", config.DEFAULT_WINDOW_SIZE))
    insights = get_inventory_insights(df, window=window)
    window_options = list(range(config.MIN_WINDOW_SIZE, config.MAX_WINDOW_SIZE + 1))

    return render_template(
        "inventory.html",
        active_page="inventory",
        source_label=source_label,
        window=window,
        window_options=window_options,
        insights=insights,
    )


# ---------------------------------------------------------------------------
# Module 7: AWS Storage Status
# ---------------------------------------------------------------------------

@app.route("/aws-status")
def aws_status():
    aws_config = config.get_aws_config_summary()
    s3_status = list_stored_csv_files()
    dynamodb_status = list_forecasts(limit=25)

    return render_template(
        "aws_status.html",
        active_page="aws_status",
        aws_config=aws_config,
        s3_status=s3_status,
        dynamodb_status=dynamodb_status,
    )


# ---------------------------------------------------------------------------
# Module 8: Inventory Management (Local Persistent Stock Tracking)
# ---------------------------------------------------------------------------

@app.route("/inventory-management")
def inventory_management():
    df, report, source_label, is_sample = get_active_dataset()
    window = parse_window_param(request.args.get("window", config.DEFAULT_WINDOW_SIZE))
    method = request.args.get("method", "WMA").strip().upper()
    if method not in ("SMA", "WMA"):
        method = "WMA"

    inventory_data = build_inventory_management_view(df, window=window, method=method)
    window_options = list(range(config.MIN_WINDOW_SIZE, config.MAX_WINDOW_SIZE + 1))

    return render_template(
        "inventory_management.html",
        active_page="inventory_management",
        source_label=source_label,
        window=window,
        method=method,
        window_options=window_options,
        inventory=inventory_data,
    )


@app.route("/inventory-management/update", methods=["POST"])
def update_inventory_stock():
    window = parse_window_param(request.form.get("window", config.DEFAULT_WINDOW_SIZE))
    method = request.form.get("method", "WMA").strip().upper()
    if method not in ("SMA", "WMA"):
        method = "WMA"

    single_product_id = request.form.get("save_single", "").strip()

    try:
        if single_product_id:
            # Update a single product row
            product_name = request.form.get(f"product_name_{single_product_id}", single_product_id)
            current_stock = int(request.form.get(f"current_stock_{single_product_id}", 0))
            min_stock = int(request.form.get(f"min_stock_{single_product_id}", 0))
            update_product_stock(
                product_id=single_product_id,
                product_name=product_name,
                current_stock=current_stock,
                min_stock_level=min_stock,
            )
            flash(
                f"Updated inventory for {product_name} "
                f"(Stock: {current_stock}, Min: {min_stock}).",
                "success",
            )
        else:
            # Bulk save all product rows displayed on the page
            product_ids = request.form.getlist("product_ids")
            updates = []
            for pid in product_ids:
                updates.append(
                    {
                        "product_id": pid,
                        "product_name": request.form.get(f"product_name_{pid}", pid),
                        "current_stock": int(request.form.get(f"current_stock_{pid}", 0)),
                        "min_stock_level": int(request.form.get(f"min_stock_{pid}", 0)),
                    }
                )
            count = bulk_update_stock(updates)
            flash(f"Saved inventory levels for {count} product(s).", "success")
    except ValueError as exc:
        flash(f"Invalid inventory input: {exc}", "danger")

    return redirect(url_for("inventory_management", window=window, method=method))


if __name__ == "__main__":
    # Run locally on http://127.0.0.1:5000
    # On EC2, run behind Gunicorn instead of Flask's debug server.
    app.run(host="127.0.0.1", port=5000, debug=True)
