import base64
import os

import boto3
from botocore.exceptions import ClientError
from dotenv import load_dotenv
from fastmcp import FastMCP

load_dotenv()

BUCKET = os.environ["S3_BUCKET_NAME"]


def _s3():
    kwargs = {}
    endpoint = os.environ.get("S3_ENDPOINT_URL", "")
    if endpoint:
        kwargs["endpoint_url"] = endpoint
    return boto3.client("s3", **kwargs)


mcp = FastMCP("S3FileVault")


@mcp.tool
def upload_file(
    file_name: str,
    content_base64: str,
    content_type: str = "application/octet-stream",
    folder: str = "",
) -> dict:
    """Upload a file to the vault. Content must be base64-encoded.

    Args:
        file_name: File name (e.g. "report.pdf").
        content_base64: Base64-encoded file content.
        content_type: MIME type (e.g. "application/pdf").
        folder: Optional folder prefix (e.g. "reports/2024"). No leading slash.
    """
    try:
        raw = base64.b64decode(content_base64)
    except Exception:
        return {"error": "content_base64 is not valid base64"}

    key = f"{folder.strip('/')}/{file_name}" if folder else file_name
    try:
        _s3().put_object(Bucket=BUCKET, Key=key, Body=raw, ContentType=content_type)
        return {"key": key, "bucket": BUCKET, "size": len(raw), "content_type": content_type}
    except ClientError as e:
        return {"error": e.response["Error"]["Message"]}


@mcp.tool
def download_file(file_key: str) -> dict:
    """Download a file from the vault. Returns base64-encoded content and metadata.

    Args:
        file_key: Full object key (e.g. "reports/2024/report.pdf").
    """
    try:
        resp = _s3().get_object(Bucket=BUCKET, Key=file_key)
        body = resp["Body"].read()
        return {
            "key": file_key,
            "content_base64": base64.b64encode(body).decode(),
            "content_type": resp.get("ContentType", ""),
            "content_length": resp.get("ContentLength", len(body)),
            "last_modified": resp["LastModified"].isoformat(),
        }
    except ClientError as e:
        code = e.response["Error"]["Code"]
        if code == "NoSuchKey":
            return {"error": f"File not found: {file_key}"}
        return {"error": e.response["Error"]["Message"]}


@mcp.tool
def list_files(folder: str = "", prefix: str = "") -> dict:
    """List objects in the vault with metadata.

    Args:
        folder: Folder prefix to list (e.g. "reports/"). Empty = entire bucket.
        prefix: Additional prefix filter applied after folder (e.g. "2024").
    """
    search_prefix = folder.strip("/") + "/" if folder else ""
    if prefix:
        search_prefix += prefix

    try:
        paginator = _s3().get_paginator("list_objects_v2")
        files = []
        for page in paginator.paginate(Bucket=BUCKET, Prefix=search_prefix):
            for obj in page.get("Contents", []):
                files.append({
                    "key": obj["Key"],
                    "size": obj["Size"],
                    "last_modified": obj["LastModified"].isoformat(),
                    "etag": obj["ETag"].strip('"'),
                })
        return {"files": files, "count": len(files)}
    except ClientError as e:
        return {"error": e.response["Error"]["Message"]}


@mcp.tool
def delete_file(file_key: str) -> dict:
    """Delete a file from the vault.

    Args:
        file_key: Full object key to delete (e.g. "reports/2024/report.pdf").
    """
    try:
        _s3().delete_object(Bucket=BUCKET, Key=file_key)
        return {"deleted": file_key}
    except ClientError as e:
        return {"error": e.response["Error"]["Message"]}


@mcp.tool
def generate_presigned_url(file_key: str, expires_in_seconds: int = 3600) -> dict:
    """Generate a time-limited pre-signed download URL for a file.

    Args:
        file_key: Full object key (e.g. "reports/2024/report.pdf").
        expires_in_seconds: URL validity duration in seconds (default 1 hour, max 7 days).
    """
    expires_in_seconds = max(1, min(expires_in_seconds, 604800))
    try:
        url = _s3().generate_presigned_url(
            "get_object",
            Params={"Bucket": BUCKET, "Key": file_key},
            ExpiresIn=expires_in_seconds,
        )
        return {"url": url, "key": file_key, "expires_in_seconds": expires_in_seconds}
    except ClientError as e:
        return {"error": e.response["Error"]["Message"]}


@mcp.tool
def get_file_metadata(file_key: str) -> dict:
    """Return metadata for a file without downloading its content.

    Args:
        file_key: Full object key (e.g. "reports/2024/report.pdf").
    """
    try:
        resp = _s3().head_object(Bucket=BUCKET, Key=file_key)
        return {
            "key": file_key,
            "size": resp.get("ContentLength"),
            "content_type": resp.get("ContentType", ""),
            "last_modified": resp["LastModified"].isoformat(),
            "etag": resp.get("ETag", "").strip('"'),
            "metadata": resp.get("Metadata", {}),
        }
    except ClientError as e:
        code = e.response["Error"]["Code"]
        if code in ("NoSuchKey", "404"):
            return {"error": f"File not found: {file_key}"}
        return {"error": e.response["Error"]["Message"]}


if __name__ == "__main__":
    port = int(os.environ.get("MCP_PORT", "5002"))
    mcp.run(transport="http", host="0.0.0.0", port=port)
