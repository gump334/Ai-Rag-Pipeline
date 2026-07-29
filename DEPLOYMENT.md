# AWS Deployment Guide

How to deploy the Local RAG Assistant into AWS, what resources it uses, and
what it costs. This guide describes a representative reference deployment
on a single GPU instance; substitute your own account, region, bucket, and
domain names throughout.

## Architecture

```mermaid
flowchart TB
    ENG[User workstation] -->|Access gateway| NGINX
    ADMIN[Administrator] -->|SSM Session Manager<br/>no SSH, no public IP| HOST

    subgraph VPC["VPC — private subnet"]
        subgraph HOST["GPU EC2 — g6.2xlarge (NVIDIA L4 24 GB)"]
            NGINX[nginx :443<br/>TLS, chat UI, proxies]
            API[FastAPI backend :8000]
            OLLAMA[Ollama :11434<br/>local chat + embedding models]
            TIMER[systemd timer<br/>ingest every 15 min]
        end
        OS[(OpenSearch 2.19<br/>VPC endpoint, SigV4)]
    end

    S3[(S3: your-docs-bucket<br/>docs/ + deploy/)]

    NGINX --> API
    NGINX -->|/llm/| OLLAMA
    API --> OLLAMA
    API -->|IAM SigV4| OS
    API --> S3
    TIMER -->|POST /ingest| API
```

Everything application-side runs as three Docker Compose services on one GPU
instance; state (documents, vector index) lives in managed services, so the
instance is disposable — stop it nights/weekends, or rebuild it from this
guide, without losing anything.

## Resource inventory

| Resource | Reference deployment | Purpose |
|---|---|---|
| GPU EC2 instance | `g6.2xlarge` (1× NVIDIA L4 24 GB), Ubuntu 24.04, 50 GB gp3 root | Runs the three containers; the L4 holds a 27B-class model fully in VRAM |
| S3 bucket | `<your-docs-bucket>` (KMS-encrypted, public access blocked) | `docs/` = knowledge base source of truth; `deploy/` = code bundles |
| OpenSearch domain | `<your-opensearch-domain>` (VPC access) | Vector + keyword index (`rag-docs`) |
| IAM instance role | Needs S3 read/write on the bucket, `es:ESHttp*` on the domain, `AmazonSSMManagedInstanceCore` | SigV4 auth to OpenSearch and S3 — no credentials on the host |
| TLS certs | `./certs/server.{crt,key}` (currently self-signed) | nginx HTTPS; replace with your organization's certs when available |
| Container registry | e.g. an ECR repository (scan-on-push) | Versioned image backup: `backend-vX.Y`/`-latest`, `frontend-vX.Y`/`-latest` |
| systemd timer | `rag-ingest.timer` | Automatic S3 → index sync |

Instance software prerequisites: Docker + Compose v2, NVIDIA driver, and the
NVIDIA Container Toolkit (`nvidia-ctk`) with the nvidia runtime registered in
`/etc/docker/daemon.json`.

## Deploying from scratch

### 1. Provision

- Launch a `g6.2xlarge` (or larger) in a private subnet with the instance
  role above. 50 GB+ gp3 root (a 27B-class model alone is ~17 GB).
- Create the S3 bucket (block public access, default encryption) and note
  the OpenSearch domain's VPC endpoint. The backend creates its index
  automatically on first run.

### 2. Ship the code

If the private subnet can't reach your git host directly, code can travel
as a git bundle through S3 instead:

```bash
# From a workstation with access to your git host:
git clone <your-repo-url>
cd local-rag-assistant
git bundle create rag.bundle main
aws s3 cp rag.bundle s3://<bucket>/deploy/rag.bundle

# On the instance (SSM session):
aws s3 cp s3://<bucket>/deploy/rag.bundle /tmp/rag.bundle
git clone -b main /tmp/rag.bundle /home/ubuntu/local-rag-assistant
```

Updates later: re-create and upload the bundle, then on the instance
`git pull /tmp/rag.bundle main` and `docker compose -f docker-compose.aws.yml
up -d --build`.

### 3. Configure

```bash
cd /home/ubuntu/local-rag-assistant
cp .env.example .env    # then set:
#   OPENSEARCH_HOST=<vpc endpoint hostname>
#   S3_BUCKET=<bucket>  S3_PREFIX=docs/
#   AWS_REGION=<your-region>
mkdir -p certs          # drop server.crt / server.key here (or self-sign)
mkdir -p logs && chown -R 10001:10001 logs   # backend container UID
```

Model choice, `VECTOR_STORE=opensearch`, `DOC_SOURCE=s3`, and `AUTH_ENABLED`
are set in `docker-compose.aws.yml`.

### 4. Launch

```bash
docker compose -f docker-compose.aws.yml up -d --build
LLM_MODEL=<your-model> ./scripts/pull_models.sh    # one-time model pull
aws s3 cp "your-docs/" s3://<bucket>/docs/ --recursive
./scripts/ingest_now.sh
sudo bash scripts/setup_ingest_timer.sh           # 15-min auto-sync
```

### 5. Verify

```bash
curl -sk https://localhost/api/health
# {"status":"ok","llm":true,"vector_store":true,"chunks_indexed":N}
```

From a workstation without direct network access, test through an SSM
tunnel:

```bash
aws ssm start-session --target <instance-id> \
  --document-name AWS-StartPortForwardingSession \
  --parameters "portNumber=443,localPortNumber=8443"
# then browse https://localhost:8443
```

## Operations

| Task | How |
|---|---|
| Update the app | Bundle → S3 → `git pull` → `compose up -d --build` (see step 2) |
| Publish images to a registry | `aws ecr get-login-password \| docker login …`, then tag the compose-built images as `<registry>/local-rag-assistant:<svc>-vX.Y` and push — gives instant rollback without rebuilding |
| Add/remove knowledge docs | `aws s3 cp` / `aws s3 rm` on `docs/` — index syncs within 15 min |
| Sync index immediately | `scripts/ingest_now.sh` or `POST /api/ingest` |
| Swap the LLM | Change `LLM_MODEL` in the compose file, `ollama pull`, restart backend |
| Stop for the night | `aws ec2 stop-instances` — all state survives; containers and timer return on boot |
| Audit trail | `logs/audit.jsonl` on the host (append-only) |

## Estimated monthly cost (on-demand, illustrative)

| Item | Rate | Business hours (~210 h/mo) | 24/7 (~730 h/mo) |
|---|---|---|---|
| EC2 g6.2xlarge | ~$1.40/hr | ~$295 | ~$1,020 |
| EBS 50 GB gp3 | ~$5/mo | $5 | $5 |
| S3 (docs + bundles) | <$1/mo | ~$1 | ~$1 |
| NAT / data transfer | minimal after initial model pull | ~$5 | ~$10 |
| OpenSearch | dedicated 2× r6g.large.search | ~$300/mo | ~$300/mo |
| **Total** | | **~$605/mo** | **~$1,335/mo** |

Notes for planning:

- **The GPU instance is the largest single line item, and it bills only
  while running.** Stopping it outside working hours cuts that portion of
  the bill by two-thirds; all state survives stop/start.
- If you can share an existing OpenSearch domain rather than standing up a
  dedicated one, that line drops to near-zero marginal cost.
- A 1-year EC2 Instance Savings Plan reduces the g6.2xlarge rate ~30% if
  24/7 operation becomes the norm.
- Scale-up path: the identical stack runs a 70b-class model on a
  g6.12xlarge (~$5.80/hr) with only a compose-file change; scale-down to
  a g4dn.xlarge (~$0.65/hr) with a smaller model is equally trivial.
