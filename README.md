# Example MCP Servers

Three standalone [Model Context Protocol](https://modelcontextprotocol.io) servers, each demonstrating a real external-dependency integration. They can be run locally with Docker Compose or deployed to a Kubernetes cluster.

| Server | External dependency | Port | Purpose |
|---|---|---|---|
| `product-catalog-mcp` | PostgreSQL | 5001 | Query/manage a product catalog with full-text search |
| `s3-file-vault-mcp` | S3-compatible storage (MinIO) | 5002 | Upload, download, and manage files in an object store |
| `log-explorer-mcp` | Elasticsearch | 5003 | Ingest and search structured application logs |

## Directory structure

```
example-mcps/
├── docker-compose.yml          # Orchestrates all infra + the 3 MCP servers locally
├── README.md
│
├── product-catalog-mcp/        # PostgreSQL-backed MCP server
│   ├── Dockerfile
│   ├── pyproject.toml          # Deps: fastmcp, python-dotenv, psycopg[binary]
│   ├── init.sql                # Schema DDL + seed data (auto-applied by Postgres)
│   └── server.py               # Tools: search_products, get_product, check_stock,
│                               #        list_categories, create_product, update_stock
│
├── s3-file-vault-mcp/          # S3/MinIO-backed MCP server
│   ├── Dockerfile
│   ├── pyproject.toml          # Deps: fastmcp, python-dotenv, boto3
│   ├── seed.py                 # Seeds 5 example objects into the bucket
│   └── server.py               # Tools: upload_file, download_file, list_files,
│                               #        delete_file, generate_presigned_url, get_file_metadata
│
├── log-explorer-mcp/           # Elasticsearch-backed MCP server
│   ├── Dockerfile
│   ├── pyproject.toml          # Deps: fastmcp, python-dotenv, elasticsearch
│   ├── seed.py                 # Seeds 20 synthetic log entries
│   └── server.py               # Tools: ingest_log, search_logs, get_error_summary,
│                               #        tail_recent, list_services
│
└── k8s/                        # Kubernetes manifests (Kustomize)
    ├── kustomization.yaml
    ├── secrets.yaml            # Secret template — fill before applying
    ├── postgres.yaml           # PostgreSQL Deployment + Service + PVC
    ├── elasticsearch.yaml      # Elasticsearch Deployment + Service + PVC
    ├── minio.yaml              # MinIO Deployment + Service + PVC + init Job
    ├── product-catalog-mcp.yaml
    ├── s3-file-vault-mcp.yaml
    └── log-explorer-mcp.yaml
```

Each server is a single-file FastMCP application (`server.py`) that exposes its tools over HTTP (`transport="http"`). Each has its own `Dockerfile` (Python 3.14-slim, dependencies installed into a venv via `uv`).

## How data is populated

All data is synthetic — nothing is pulled from any external source.

- **Product Catalog** — `init.sql` seeds 4 categories and 22 products automatically on first Postgres start.
- **S3 File Vault** — starts with an empty `file-vault` bucket. Run `seed.py` to upload 5 example files, or use the `upload_file` tool directly.
- **Log Explorer** — starts with an empty `logs` index. Run `seed.py` to ingest 20 synthetic log entries, or use the `ingest_log` tool directly.

---

## Option A: Run locally with Docker Compose

Requires Docker and Docker Compose.

```bash
docker compose up -d --build
docker compose ps   # wait until all services are healthy
```

The MCP servers are available at:
- Product Catalog → `http://localhost:5001/mcp`
- S3 File Vault → `http://localhost:5002/mcp`
- Log Explorer → `http://localhost:5003/mcp`

MinIO web console: `http://localhost:9011` (login `minioadmin` / `minioadmin`)

**Seed example data (optional):**
```bash
docker compose run --rm seed-s3
docker compose run --rm seed-logs
```

**Quick smoke test:**
```bash
curl -s -X POST http://localhost:5001/mcp \
  -H "Content-Type: application/json" \
  -d '{"jsonrpc":"2.0","method":"tools/call","params":{"name":"list_categories","arguments":{}},"id":1}'
```

**Tear down:**
```bash
docker compose down -v
```

---

## Option B: Deploy to Kubernetes

The `k8s/` directory contains Kustomize manifests that deploy all three MCP servers **plus** their dependencies (PostgreSQL, Elasticsearch, MinIO) into a single namespace.

### Prerequisites

- `kubectl` configured to point at your cluster
- An existing namespace to deploy into (the manifests default to `yun` — change `namespace:` in `k8s/kustomization.yaml` and all other files if needed)
- A container registry to push your images to

### 1. Build and push images

```bash
docker build -t <your-registry>/product-catalog-mcp:0.1.0 ./product-catalog-mcp
docker build -t <your-registry>/s3-file-vault-mcp:0.1.0   ./s3-file-vault-mcp
docker build -t <your-registry>/log-explorer-mcp:0.1.0    ./log-explorer-mcp

docker push <your-registry>/product-catalog-mcp:0.1.0
docker push <your-registry>/s3-file-vault-mcp:0.1.0
docker push <your-registry>/log-explorer-mcp:0.1.0
```

### 2. Update image references

In each of `k8s/product-catalog-mcp.yaml`, `k8s/s3-file-vault-mcp.yaml`, and `k8s/log-explorer-mcp.yaml`, replace `<your-registry>/...:0.1.0` with the actual image paths you pushed.

### 3. Create the secret

```bash
kubectl create secret generic mcp-secrets \
  --namespace yun \
  --from-literal=pg-password='<your-postgres-password>' \
  --from-literal=aws-access-key-id='<your-minio-access-key>' \
  --from-literal=aws-secret-access-key='<your-minio-secret-key>' \
  --dry-run=client -o yaml | kubectl apply -f -
```

> The `k8s/secrets.yaml` file contains placeholder values (`changeme`) and is provided as a reference only. Use the command above to create the real secret — do not commit real credentials.

### 4. Apply everything

```bash
kubectl apply -k k8s/
```

This deploys PostgreSQL, Elasticsearch, MinIO, the bucket-init Job, and all three MCP servers in one shot.

### 5. Verify

```bash
kubectl get pods -n yun
kubectl logs -n yun deployment/product-catalog-mcp
kubectl logs -n yun deployment/elasticsearch
```

### 6. Access the servers

The Services are `ClusterIP` (in-cluster only). To test from your local machine:

```bash
kubectl port-forward -n yun svc/product-catalog-mcp 5001:5001
kubectl port-forward -n yun svc/s3-file-vault-mcp   5002:5002
kubectl port-forward -n yun svc/log-explorer-mcp    5003:5003
```

Then hit `http://localhost:5001/mcp`, `http://localhost:5002/mcp`, `http://localhost:5003/mcp`.

To expose permanently via an Ingress, add an `ingress.yaml` pointing at each Service.

### Notes

- **Elasticsearch** uses `node.store.allow_mmap=false` to avoid needing a privileged init container (`vm.max_map_count` sysctl). This is slightly slower but compatible with `restricted` PodSecurity policy.
- **All manifests comply with `restricted:latest` PodSecurity** (`runAsNonRoot`, `allowPrivilegeEscalation: false`, `capabilities.drop: ALL`, `seccompProfile: RuntimeDefault`).
- **PVC sizes:** Postgres 2Gi, Elasticsearch 5Gi, MinIO 10Gi — adjust in the respective YAML files before applying.
