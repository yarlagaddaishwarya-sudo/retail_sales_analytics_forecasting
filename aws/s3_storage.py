"""
aws/s3_storage.py
-----------------
Handles storing and listing uploaded historical sales CSV files.

Modes:
  - LOCAL mode (default): Stores files in the local `uploads/` folder and
    tracks metadata in `data/local_s3_files.json`. No AWS credentials required.
  - AWS mode (`STORAGE_MODE=aws`): Uses Boto3 to upload and list CSV files in
    an Amazon S3 bucket configured via environment variables or IAM Role.
"""

import json
from datetime import datetime, timezone
from pathlib import Path

from config import (
    AWS_REGION,
    S3_BUCKET_NAME,
    LOCAL_S3_METADATA_FILE,
    UPLOAD_DIR,
    is_aws_mode,
)


def _load_local_metadata() -> list:
    """Load local mock S3 file metadata from JSON."""
    if not LOCAL_S3_METADATA_FILE.exists():
        return []
    try:
        return json.loads(LOCAL_S3_METADATA_FILE.read_text(encoding="utf-8"))
    except Exception:
        return []


def _save_local_metadata(items: list) -> None:
    """Save local mock S3 file metadata to JSON."""
    LOCAL_S3_METADATA_FILE.write_text(json.dumps(items, indent=2), encoding="utf-8")


def upload_csv_to_storage(local_file_path: str, original_filename: str) -> dict:
    """
    Upload a CSV file to Amazon S3 (in AWS mode) or record it in local mock
    storage (in LOCAL mode).

    Returns a dictionary describing the result.
    """
    timestamp = datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S")
    object_key = f"sales-datasets/{timestamp}_{original_filename}"
    uploaded_at = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC")
    file_size = Path(local_file_path).stat().st_size

    if is_aws_mode():
        if not S3_BUCKET_NAME:
            return {
                "success": False,
                "mode": "aws",
                "message": "S3_BUCKET_NAME is not configured in environment variables.",
            }
        try:
            import boto3
            from botocore.exceptions import BotoCoreError, ClientError

            # Boto3 automatically uses IAM Role (on EC2) or env vars / aws configure
            s3_client = boto3.client("s3", region_name=AWS_REGION)
            s3_client.upload_file(
                Filename=str(local_file_path),
                Bucket=S3_BUCKET_NAME,
                Key=object_key,
                ExtraArgs={"ContentType": "text/csv"},
            )
            return {
                "success": True,
                "mode": "aws",
                "bucket": S3_BUCKET_NAME,
                "key": object_key,
                "size_bytes": file_size,
                "uploaded_at": uploaded_at,
                "message": f"Uploaded to s3://{S3_BUCKET_NAME}/{object_key}",
            }
        except (BotoCoreError, ClientError, Exception) as exc:
            return {
                "success": False,
                "mode": "aws",
                "message": f"AWS S3 upload failed: {exc}",
            }

    # --- LOCAL / MOCK MODE ---
    items = _load_local_metadata()
    record = {
        "bucket": "local-mock-bucket",
        "key": object_key,
        "original_filename": original_filename,
        "local_path": str(Path(local_file_path).relative_to(UPLOAD_DIR.parent)),
        "size_bytes": file_size,
        "uploaded_at": uploaded_at,
        "storage": "Local Mock S3",
    }
    items.insert(0, record)
    _save_local_metadata(items[:50])

    return {
        "success": True,
        "mode": "local",
        "bucket": "local-mock-bucket",
        "key": object_key,
        "size_bytes": file_size,
        "uploaded_at": uploaded_at,
        "message": (
            f"Saved locally as '{original_filename}' (Mock S3 mode — "
            "no AWS credentials needed)."
        ),
    }


def list_stored_csv_files() -> dict:
    """List CSV files stored in S3 (AWS mode) or local mock storage (LOCAL mode)."""
    if is_aws_mode():
        if not S3_BUCKET_NAME:
            return {
                "mode": "aws",
                "connected": False,
                "files": [],
                "message": "S3_BUCKET_NAME is not set.",
            }
        try:
            import boto3
            from botocore.exceptions import BotoCoreError, ClientError

            s3_client = boto3.client("s3", region_name=AWS_REGION)
            response = s3_client.list_objects_v2(
                Bucket=S3_BUCKET_NAME,
                Prefix="sales-datasets/",
            )
            files = []
            for obj in response.get("Contents", []):
                files.append(
                    {
                        "bucket": S3_BUCKET_NAME,
                        "key": obj["Key"],
                        "size_bytes": obj["Size"],
                        "uploaded_at": obj["LastModified"].strftime("%Y-%m-%d %H:%M:%S UTC"),
                        "storage": "Amazon S3",
                    }
                )
            files.sort(key=lambda x: x["uploaded_at"], reverse=True)
            return {
                "mode": "aws",
                "connected": True,
                "files": files,
                "message": f"Connected to s3://{S3_BUCKET_NAME}",
            }
        except (BotoCoreError, ClientError, Exception) as exc:
            return {
                "mode": "aws",
                "connected": False,
                "files": [],
                "message": f"Could not connect to S3: {exc}",
            }

    # --- LOCAL / MOCK MODE ---
    return {
        "mode": "local",
        "connected": True,
        "files": _load_local_metadata(),
        "message": "Running in Local Mock S3 mode (files stored inside uploads/).",
    }
