"""
aws/lambda_function.py
----------------------
Standalone AWS Lambda function to receive retail demand forecast data
and store it in Amazon DynamoDB.

Deployment Notes:
  1. Upload this file as a Lambda function (Python 3.12 runtime).
  2. Set environment variable `DYNAMODB_TABLE_NAME` (default: RetailDemandForecasts).
  3. Attach an IAM Execution Role with `dynamodb:PutItem` permission on the table.
  4. Never hardcode AWS access keys inside Lambda — IAM Roles provide credentials automatically.

Expected event payload (JSON object or API Gateway body string):
{
    "product_id": "P001",
    "product_name": "Wireless Mouse",
    "forecast_date": "2026-04-27",
    "forecast_method": "WMA",
    "window_size": 3,
    "predicted_quantity": 48.5
}
"""

import json
import os
import uuid
from datetime import datetime, timezone
from decimal import Decimal

import boto3

TABLE_NAME = os.environ.get("DYNAMODB_TABLE_NAME", "RetailDemandForecasts")
REQUIRED_FIELDS = [
    "product_id",
    "forecast_date",
    "forecast_method",
    "predicted_quantity",
]


def lambda_handler(event, context):
    """AWS Lambda entry point."""
    try:
        # Support both direct Lambda invoke and API Gateway proxy events
        if isinstance(event, dict) and "body" in event:
            body = event["body"]
            data = json.loads(body) if isinstance(body, str) else body
        else:
            data = event

        if not isinstance(data, dict):
            return _response(400, {"error": "Invalid JSON payload."})

        # Validate required fields
        missing = [field for field in REQUIRED_FIELDS if field not in data]
        if missing:
            return _response(
                400,
                {"error": f"Missing required field(s): {', '.join(missing)}"},
            )

        created_at = data.get("created_at") or datetime.now(timezone.utc).strftime(
            "%Y-%m-%d %H:%M:%S UTC"
        )
        forecast_id = data.get("forecast_id") or (
            f"{data['product_id']}_{data['forecast_date']}_"
            f"{str(data['forecast_method']).upper()}_{uuid.uuid4().hex[:6]}"
        )

        # Build DynamoDB item (floats must be converted to Decimal)
        item = {
            "forecast_id": str(forecast_id),
            "product_id": str(data["product_id"]),
            "product_name": str(data.get("product_name", data["product_id"])),
            "forecast_date": str(data["forecast_date"]),
            "forecast_method": str(data["forecast_method"]).upper(),
            "window_size": int(data.get("window_size", 3)),
            "predicted_quantity": Decimal(str(round(float(data["predicted_quantity"]), 2))),
            "created_at": str(created_at),
        }

        # Boto3 uses the Lambda IAM Execution Role credentials automatically
        dynamodb = boto3.resource("dynamodb")
        table = dynamodb.Table(TABLE_NAME)
        table.put_item(Item=item)

        return _response(
            200,
            {
                "message": "Forecast saved successfully to DynamoDB.",
                "table": TABLE_NAME,
                "forecast_id": forecast_id,
            },
        )

    except Exception as exc:
        return _response(500, {"error": f"Failed to save forecast: {str(exc)}"})


def _response(status_code: int, body: dict) -> dict:
    """Format a standard API Gateway / Lambda JSON response."""
    return {
        "statusCode": status_code,
        "headers": {"Content-Type": "application/json"},
        "body": json.dumps(body),
    }
