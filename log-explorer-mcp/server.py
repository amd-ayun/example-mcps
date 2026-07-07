import os
from datetime import datetime, timedelta, timezone

from dotenv import load_dotenv
from elasticsearch import Elasticsearch
from fastmcp import FastMCP

load_dotenv()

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
    "settings": {
        "number_of_shards": 1,
        "number_of_replicas": 0,
    },
}


def _build_es() -> Elasticsearch:
    kwargs: dict = {"hosts": [os.environ.get("ES_URL", "http://localhost:9200")]}
    api_key = os.environ.get("ES_API_KEY", "")
    if api_key:
        kwargs["api_key"] = api_key
    return Elasticsearch(**kwargs)


ES = _build_es()


def _ensure_index() -> None:
    if not ES.indices.exists(index=INDEX):
        ES.indices.create(index=INDEX, mappings=INDEX_MAPPING["mappings"], settings=INDEX_MAPPING["settings"])


_ensure_index()

mcp = FastMCP("LogExplorer")


@mcp.tool
def ingest_log(
    level: str,
    message: str,
    service: str,
    metadata: dict | None = None,
) -> dict:
    """Index a single log entry. Timestamp is set to now (UTC) automatically.

    Args:
        level: Log level — ERROR, WARN, INFO, or DEBUG (case-insensitive).
        message: The log message text.
        service: Name of the service that produced this log (e.g. "auth-service").
        metadata: Optional dict of additional structured fields.
    """
    try:
        doc = {
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "level": level.upper(),
            "service": service,
            "message": message,
            "metadata": metadata or {},
        }
        result = ES.index(index=INDEX, document=doc)
        return {"id": result["_id"], "result": result["result"]}
    except Exception as e:
        return {"error": str(e)}


@mcp.tool
def search_logs(
    query: str,
    level: str = "",
    service: str = "",
    start_time: str = "",
    end_time: str = "",
    size: int = 50,
) -> dict:
    """Full-text and filtered search over log messages.

    Args:
        query: Free-text search against the message field.
        level: Filter to a specific log level (e.g. "ERROR"). Empty = all levels.
        service: Filter to a specific service name. Empty = all services.
        start_time: ISO 8601 lower bound (e.g. "2024-01-01T00:00:00Z"). Empty = no lower bound.
        end_time: ISO 8601 upper bound. Empty = no upper bound.
        size: Number of results to return (max 200).
    """
    size = min(size, 200)
    filters = []

    if level:
        filters.append({"term": {"level": level.upper()}})
    if service:
        filters.append({"term": {"service": service}})

    range_clause: dict = {}
    if start_time:
        range_clause["gte"] = start_time
    if end_time:
        range_clause["lte"] = end_time
    if range_clause:
        filters.append({"range": {"timestamp": range_clause}})

    must = {"match": {"message": query}} if query else {"match_all": {}}

    try:
        resp = ES.search(
            index=INDEX,
            query={"bool": {"must": must, "filter": filters}},
            sort=[{"timestamp": "desc"}],
            size=size,
        )
        hits = resp["hits"]["hits"]
        return {
            "total": resp["hits"]["total"]["value"],
            "items": [{"id": h["_id"], **h["_source"]} for h in hits],
        }
    except Exception as e:
        return {"error": str(e)}


@mcp.tool
def get_error_summary(service: str = "", hours: int = 24) -> dict:
    """Aggregation: count of ERROR-level logs grouped by service and top message patterns.

    Args:
        service: Restrict to a specific service. Empty = all services.
        hours: Look back this many hours from now (default 24).
    """
    since = (datetime.now(timezone.utc) - timedelta(hours=hours)).isoformat()
    filters: list = [
        {"term": {"level": "ERROR"}},
        {"range": {"timestamp": {"gte": since}}},
    ]
    if service:
        filters.append({"term": {"service": service}})

    try:
        resp = ES.search(
            index=INDEX,
            query={"bool": {"filter": filters}},
            size=0,
            aggs={
                "by_service": {
                    "terms": {"field": "service", "size": 50},
                    "aggs": {
                        "top_messages": {
                            "significant_text": {"field": "message", "size": 5}
                        }
                    },
                }
            },
        )
        buckets = resp["aggregations"]["by_service"]["buckets"]
        summary = [
            {
                "service": b["key"],
                "error_count": b["doc_count"],
                "top_messages": [
                    {"message": m["key"], "count": m["doc_count"]}
                    for m in b["top_messages"]["buckets"]
                ],
            }
            for b in buckets
        ]
        return {"since": since, "summary": summary}
    except Exception as e:
        return {"error": str(e)}


@mcp.tool
def tail_recent(service: str = "", size: int = 50) -> dict:
    """Return the most recent log entries sorted by timestamp descending.

    Args:
        service: Restrict to a specific service. Empty = all services.
        size: Number of entries to return (max 200).
    """
    size = min(size, 200)
    filters = []
    if service:
        filters.append({"term": {"service": service}})

    query = {"bool": {"filter": filters}} if filters else {"match_all": {}}

    try:
        resp = ES.search(
            index=INDEX,
            query=query,
            sort=[{"timestamp": "desc"}],
            size=size,
        )
        hits = resp["hits"]["hits"]
        return {
            "total": resp["hits"]["total"]["value"],
            "items": [{"id": h["_id"], **h["_source"]} for h in hits],
        }
    except Exception as e:
        return {"error": str(e)}


@mcp.tool
def list_services() -> dict:
    """Return all distinct service names found in the logs index."""
    try:
        resp = ES.search(
            index=INDEX,
            query={"match_all": {}},
            size=0,
            aggs={"services": {"terms": {"field": "service", "size": 1000}}},
        )
        services = [b["key"] for b in resp["aggregations"]["services"]["buckets"]]
        return {"services": services}
    except Exception as e:
        return {"error": str(e)}


if __name__ == "__main__":
    port = int(os.environ.get("MCP_PORT", "5003"))
    mcp.run(transport="http", host="0.0.0.0", port=port)
