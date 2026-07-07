"""Populate Elasticsearch with synthetic log entries.

Idempotent-ish: each run appends a fresh batch of demo logs. Timestamps are
computed relative to the container's current time so tail_recent / get_error_summary
return useful results immediately.

Run inside the Docker network (see docker-compose `seed` profile) so it can
reach Elasticsearch at the internal endpoint.
"""
import os
from datetime import datetime, timedelta, timezone

from elasticsearch import Elasticsearch, helpers

INDEX = os.environ.get("ES_INDEX", "logs")

INDEX_MAPPING = {
    "mappings": {
        "properties": {
            "timestamp": {"type": "date"},
            "level":     {"type": "keyword"},
            "service":   {"type": "keyword"},
            "message":   {"type": "text", "analyzer": "standard"},
            "metadata":  {"type": "object", "dynamic": True},
        }
    },
    "settings": {"number_of_shards": 1, "number_of_replicas": 0},
}


def _build_es() -> Elasticsearch:
    kwargs: dict = {"hosts": [os.environ.get("ES_URL", "http://localhost:9200")]}
    api_key = os.environ.get("ES_API_KEY", "")
    if api_key:
        kwargs["api_key"] = api_key
    return Elasticsearch(**kwargs)


# (minutes_ago, level, service, message, metadata)
SAMPLE_LOGS = [
    (240, "INFO",  "auth-service",    "user login succeeded",                     {"user_id": 1042, "ip": "10.0.0.14"}),
    (238, "INFO",  "auth-service",    "issued access token",                      {"user_id": 1042, "ttl_s": 3600}),
    (235, "WARN",  "auth-service",    "login throttled after repeated attempts",  {"user_id": 2210, "attempts": 5}),
    (230, "ERROR", "auth-service",    "token validation failed: signature mismatch", {"user_id": 2210}),
    (210, "INFO",  "order-service",   "order created",                            {"order_id": "A-5501", "total": 149.99}),
    (205, "INFO",  "order-service",   "payment captured",                         {"order_id": "A-5501", "gateway": "stripe"}),
    (200, "ERROR", "order-service",   "payment gateway timeout",                  {"order_id": "A-5502", "gateway": "stripe"}),
    (198, "ERROR", "order-service",   "payment gateway timeout",                  {"order_id": "A-5503", "gateway": "stripe"}),
    (190, "WARN",  "order-service",   "inventory low for sku AUR-HDPH",           {"sku": "AUR-HDPH", "on_hand": 4}),
    (160, "INFO",  "catalog-service", "reindexed product catalog",               {"products": 22, "duration_ms": 812}),
    (150, "DEBUG", "catalog-service", "cache miss for query 'headphones'",        {"query": "headphones"}),
    (120, "ERROR", "catalog-service", "database connection pool exhausted",       {"pool_size": 20, "waiters": 7}),
    (90,  "INFO",  "gateway",         "health check passed",                      {"upstreams_ok": 4}),
    (75,  "WARN",  "gateway",         "upstream latency above threshold",         {"upstream": "order-service", "p99_ms": 1450}),
    (60,  "ERROR", "gateway",         "502 from upstream",                        {"upstream": "order-service", "status": 502}),
    (45,  "INFO",  "auth-service",    "password reset requested",                 {"user_id": 3390}),
    (30,  "INFO",  "order-service",   "order shipped",                            {"order_id": "A-5501", "carrier": "UPS"}),
    (20,  "DEBUG", "gateway",         "routing table refreshed",                  {"routes": 12}),
    (10,  "WARN",  "catalog-service", "slow query detected",                      {"query_ms": 920}),
    (2,   "INFO",  "auth-service",    "user logout",                              {"user_id": 1042}),
]


def main() -> None:
    es = _build_es()
    if not es.indices.exists(index=INDEX):
        es.indices.create(index=INDEX, mappings=INDEX_MAPPING["mappings"], settings=INDEX_MAPPING["settings"])

    now = datetime.now(timezone.utc)
    actions = [
        {
            "_index": INDEX,
            "_source": {
                "timestamp": (now - timedelta(minutes=mins)).isoformat(),
                "level": level,
                "service": service,
                "message": message,
                "metadata": metadata,
            },
        }
        for mins, level, service, message, metadata in SAMPLE_LOGS
    ]
    success, _ = helpers.bulk(es, actions)
    es.indices.refresh(index=INDEX)
    print(f"Done. Indexed {success} synthetic log entries into '{INDEX}'.")


if __name__ == "__main__":
    main()
