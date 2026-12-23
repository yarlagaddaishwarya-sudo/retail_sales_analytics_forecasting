"""
config.py
---------
Centralized configuration for the Retail Sales Analytics &
Moving-Average Demand Forecasting Platform.

All AWS settings are loaded from environment variables so that
credentials are NEVER hardcoded in the source code.
"""

import os
from pathlib import Path
from dotenv import load_dotenv

# Load environment variables from a local .env file if present
load_dotenv()

# Base project directory
BASE_DIR = Path(__file__).resolve().parent

# File paths
DATA_DIR = BASE_DIR / "data"
UPLOAD_DIR = BASE_DIR / "uploads"
SAMPLE_DATA_PATH = DATA_DIR / "sample_sales.csv"

# Local mock storage files (used when STORAGE_MODE="local")
LOCAL_FORECASTS_FILE = DATA_DIR / "local_forecasts.json"
LOCAL_S3_METADATA_FILE = DATA_DIR / "local_s3_files.json"
LOCAL_INVENTORY_FILE = DATA_DIR / "inventory_stock.json"

# Ensure required folders exist
DATA_DIR.mkdir(parents=True, exist_ok=True)
UPLOAD_DIR.mkdir(parents=True, exist_ok=True)

# Flask configuration
SECRET_KEY = os.getenv("SECRET_KEY", "dev-retail-forecasting-secret-key")
MAX_CONTENT_LENGTH = 5 * 1024 * 1024  # 5 MB CSV upload limit
ALLOWED_EXTENSIONS = {"csv"}

# Required columns for uploaded retail sales datasets
REQUIRED_COLUMNS = [
    "Date",
    "Product_ID",
    "Product_Name",
    "Quantity_Sold",
    "Unit_Price",
    "Total_Sales",
]

# Forecasting defaults
DEFAULT_WINDOW_SIZE = 3
MIN_WINDOW_SIZE = 2
MAX_WINDOW_SIZE = 6

# Simple inventory rule thresholds (percentage change vs historical average)
TREND_UP_THRESHOLD = 0.05     # > +5%  => Increasing demand
TREND_DOWN_THRESHOLD = -0.05  # < -5%  => Decreasing demand
RESTOCK_GROWTH_THRESHOLD = 0.08  # > +8% above average weekly demand => suggest restocking
SAFETY_STOCK_FACTOR = 1.20    # Recommend holding 120% of predicted next-week demand

# AWS Configuration (loaded strictly from environment variables)
# Default mode is "local" so the app works immediately without AWS credentials.
STORAGE_MODE = os.getenv("STORAGE_MODE", "local").strip().lower()
AWS_REGION = os.getenv("AWS_REGION", "us-east-1").strip()
S3_BUCKET_NAME = os.getenv("S3_BUCKET_NAME", "").strip()
DYNAMODB_TABLE_NAME = os.getenv("DYNAMODB_TABLE_NAME", "RetailDemandForecasts").strip()
LAMBDA_FUNCTION_NAME = os.getenv("LAMBDA_FUNCTION_NAME", "").strip()
USE_LAMBDA_FOR_FORECASTS = os.getenv("USE_LAMBDA_FOR_FORECASTS", "false").strip().lower() == "true"


def is_aws_mode() -> bool:
    """Return True when real AWS integration is explicitly enabled."""
    return STORAGE_MODE == "aws"


def get_aws_config_summary() -> dict:
    """Return non-sensitive AWS configuration details for display on the UI."""
    # Note: We only check whether credential env vars exist, NEVER expose their values.
    has_env_creds = bool(
        os.getenv("AWS_ACCESS_KEY_ID") and os.getenv("AWS_SECRET_ACCESS_KEY")
    )
    return {
        "storage_mode": "aws" if is_aws_mode() else "local",
        "aws_region": AWS_REGION,
        "s3_bucket": S3_BUCKET_NAME or "(not configured)",
        "dynamodb_table": DYNAMODB_TABLE_NAME,
        "lambda_function": LAMBDA_FUNCTION_NAME or "(not configured)",
        "use_lambda": USE_LAMBDA_FOR_FORECASTS,
        "credentials_in_env": has_env_creds,
    }
