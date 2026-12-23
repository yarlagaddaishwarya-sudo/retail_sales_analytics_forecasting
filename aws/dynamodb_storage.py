"""
aws/dynamodb_storage.py
-----------------------
Handles storing and retrieving product-level demand forecasts.

Stored fields for each forecast:
  - product_id
  - product_name
  - forecast_date
  - forecast_method (SMA or WMA)
  - window_size
  - predicted_quantity
  - created_at

Modes:
  - LOCAL mode (default): Saves records in `data/local_forecasts.json`.
  - AWS mode (`STORAGE_MODE=aws`):
      * If `USE_LAMBDA_FOR_FORECASTS=true`, invokes the AWS Lambda function
        defined in `aws/lambda_function.py`.
      * Otherwise writes directly to Amazon DynamoDB using Boto3.
"""

import json
import uuid
from datetime import datetime, timezone
from decimal import Decimal

from config import (
    AWS_REGION,
    DYNAMODB_TABLE_NAME,
    LAMBDA_FUNCTION_NAME,
    LOCAL_FORECASTS_FILE,
    USE_LAMBDA_FOR_FORECASTS,
    is_aws_mode,
)


def _load_local_forecasts() -> list:
    """Load saved forecasts from the local mock JSON file."""
    if not LOCAL_FORECASTS_FILE.exists():
        return []
    try:
        return json.loads(LOCAL_FORECASTS_FILE.read_text(encoding="utf-8"))
    except Exception:
        return []


def _save_local_forecasts(items: list) -> None:
    """Save forecasts to the local mock JSON file."""
    LOCAL_FORECASTS_FILE.write_text(json.dumps(items, indent=2), encoding="utf-8")


def save_forecast(
    product_id: str,
    product_name: str,
    forecast_date: str,
    forecast_method: str,
    predicted_quantity: float,
    window_size: int,
) -> dict:
    """
    Save a demand forecast record to DynamoDB (or via Lambda) in AWS mode,
    or to a local JSON file in LOCAL mode.
    """
    created_at = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC")
    forecast_id = f"{product_id}_{forecast_date}_{forecast_method}_{uuid.uuid4().hex[:6]}"

    record = {
        "forecast_id": forecast_id,
        "product_id": str(product_id),
        "product_name": str(product_name),
        "forecast_date": str(forecast_date),
        "forecast_method": str(forecast_method).upper(),
        "window_size": int(window_size),
        "predicted_quantity": round(float(predicted_quantity), 2),
        "created_at": created_at,
    }

    if is_aws_mode():
        # Option A: Invoke AWS Lambda function (which then writes to DynamoDB)
        if USE_LAMBDA_FOR_FORECASTS and LAMBDA_FUNCTION_NAME:
            try:
                import boto3
                from botocore.exceptions import BotoCoreError, ClientError

                lambda_client = boto3.client("lambda", region_name=AWS_REGION)
                response = lambda_client.invoke(
                    FunctionName=LAMBDA_FUNCTION_NAME,
                    InvocationType="RequestResponse",
                    Payload=json.dumps(record).encode("utf-8"),
                )
                payload_text = response["Payload"].read().decode("utf-8")
                payload_data = json.loads(payload_text) if payload_text else {}
                status_code = payload_data.get("statusCode", response.get("StatusCode", 200))

                if 200 <= int(status_code) < 300:
                    return {
                        "success": True,
                        "mode": "aws-lambda",
                        "record": record,
                        "message": f"Forecast saved via AWS Lambda '{LAMBDA_FUNCTION_NAME}'.",
                    }
                return {
                    "success": False,
                    "mode": "aws-lambda",
                    "message": f"Lambda returned error: {payload_data}",
                }
            except (BotoCoreError, ClientError, Exception) as exc:
                return {
                    "success": False,
                    "mode": "aws-lambda",
                    "message": f"AWS Lambda invocation failed: {exc}",
                }

        # Option B: Write directly to Amazon DynamoDB
        try:
            import boto3
            from botocore.exceptions import BotoCoreError, ClientError

            dynamodb = boto3.resource("dynamodb", region_name=AWS_REGION)
            table = dynamodb.Table(DYNAMODB_TABLE_NAME)

            # DynamoDB requires Decimal instead of Python float
            dynamo_item = {
                **record,
                "predicted_quantity": Decimal(str(record["predicted_quantity"])),
            }
            table.put_item(Item=dynamo_item)
            return {
                "success": True,
                "mode": "aws-dynamodb",
                "record": record,
                "message": f"Forecast saved to DynamoDB table '{DYNAMODB_TABLE_NAME}'.",
            }
        except (BotoCoreError, ClientError, Exception) as exc:
            return {
                "success": False,
                "mode": "aws-dynamodb",
                "message": f"AWS DynamoDB save failed: {exc}",
            }

    # --- LOCAL / MOCK MODE ---
    items = _load_local_forecasts()
    record["storage"] = "Local Mock DynamoDB"
    items.insert(0, record)
    _save_local_forecasts(items[:100])

    return {
        "success": True,
        "mode": "local",
        "record": record,
        "message": (
            f"Saved {record['forecast_method']} forecast for {record['product_name']} "
            "(Local Mock DynamoDB mode)."
        ),
    }


def list_forecasts(limit: int = 25) -> dict:
    """List saved forecasts from DynamoDB (AWS mode) or local JSON (LOCAL mode)."""
    if is_aws_mode():
        try:
            import boto3
            from botocore.exceptions import BotoCoreError, ClientError

            dynamodb = boto3.resource("dynamodb", region_name=AWS_REGION)
            table = dynamodb.Table(DYNAMODB_TABLE_NAME)
            response = table.scan(Limit=limit)
            items = []
            for raw in response.get("Items", []):
                items.append(
                    {
                        "forecast_id": raw.get("forecast_id", ""),
                        "product_id": raw.get("product_id", ""),
                        "product_name": raw.get("product_name", raw.get("product_id", "")),
                        "forecast_date": raw.get("forecast_date", ""),
                        "forecast_method": raw.get("forecast_method", ""),
                        "window_size": int(raw.get("window_size", 0)),
                        "predicted_quantity": float(raw.get("predicted_quantity", 0)),
                        "created_at": raw.get("created_at", ""),
                        "storage": "Amazon DynamoDB",
                    }
                )
            items.sort(key=lambda x: x["created_at"], reverse=True)
            return {
                "mode": "aws",
                "connected": True,
                "forecasts": items[:limit],
                "message": f"Connected to DynamoDB table '{DYNAMODB_TABLE_NAME}'.",
            }
        except (BotoCoreError, ClientError, Exception) as exc:
            return {
                "mode": "aws",
                "connected": False,
                "forecasts": [],
                "message": f"Could not read DynamoDB table: {exc}",
            }

    # --- LOCAL / MOCK MODE ---
    return {
        "mode": "local",
        "connected": True,
        "forecasts": _load_local_forecasts()[:limit],
        "message": "Running in Local Mock DynamoDB mode (stored in data/local_forecasts.json).",
    }
