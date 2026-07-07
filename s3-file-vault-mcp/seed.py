"""Populate the file vault with synthetic sample objects.

Idempotent: safe to run more than once (put_object overwrites by key).
Run inside the Docker network (see docker-compose `seed` profile) so it can
reach MinIO at the internal endpoint.
"""
import os

import boto3
from botocore.exceptions import ClientError

BUCKET = os.environ["S3_BUCKET_NAME"]


def _s3():
    kwargs = {}
    endpoint = os.environ.get("S3_ENDPOINT_URL", "")
    if endpoint:
        kwargs["endpoint_url"] = endpoint
    return boto3.client("s3", **kwargs)


SAMPLE_OBJECTS = [
    (
        "readme.txt",
        "text/plain",
        b"Welcome to the File Vault demo bucket.\n"
        b"All files here are synthetic samples for testing MCP tools.\n",
    ),
    (
        "reports/q1-summary.md",
        "text/markdown",
        b"# Q1 Summary (Sample)\n\n"
        b"- Revenue: $1.2M (fictional)\n"
        b"- New customers: 340\n"
        b"- Churn: 2.1%\n\n"
        b"_This document is synthetic demo data._\n",
    ),
    (
        "reports/inventory-snapshot.csv",
        "text/csv",
        b"sku,product,warehouse,on_hand\n"
        b"AUR-HDPH,Aurora Wireless Headphones,SEA-1,120\n"
        b"PLS-SW2,Pulse Smartwatch S2,SEA-1,75\n"
        b"NMB-CAM,Nimbus 4K Webcam,ATL-2,200\n"
        b"VLT-65W,VoltEdge USB-C Charger 65W,ATL-2,340\n",
    ),
    (
        "config/app-settings.json",
        "application/json",
        b'{\n  "feature_flags": {\n    "new_search": true,\n    "beta_upload": false\n  },\n'
        b'  "max_upload_mb": 25,\n  "region": "us-east-1"\n}\n',
    ),
    (
        "logs/import-2026-07-06.log",
        "text/plain",
        b"2026-07-06T08:00:01Z INFO  import started\n"
        b"2026-07-06T08:00:04Z INFO  processed 1,204 rows\n"
        b"2026-07-06T08:00:04Z WARN  3 rows skipped (missing sku)\n"
        b"2026-07-06T08:00:05Z INFO  import complete\n",
    ),
]


def main() -> None:
    s3 = _s3()
    for key, content_type, body in SAMPLE_OBJECTS:
        s3.put_object(Bucket=BUCKET, Key=key, Body=body, ContentType=content_type)
        print(f"uploaded s3://{BUCKET}/{key} ({len(body)} bytes)")
    print(f"Done. Seeded {len(SAMPLE_OBJECTS)} objects into '{BUCKET}'.")


if __name__ == "__main__":
    try:
        main()
    except ClientError as e:
        raise SystemExit(f"Seed failed: {e.response['Error']['Message']}")
