# Local RAG Assistant

An AI operational assistant for teams managing their own internal documentation — runbooks, SOPs, policies, whatever your library covers. Users ask questions in a chat UI; the assistant answers from an approved documentation library with every answer backed by source citations — it never answers from general model knowledge, and it never calls a cloud LLM API.

- **Purpose, design, traffic flow, and data boundary:** [ARCHITECTURE.md](ARCHITECTURE.md)
- **Deployment guide, diagram, and costs:** [DEPLOYMENT.md](DEPLOYMENT.md)

## Quick start

```bash
# Local dev (Mac, Ollama)
docker compose -f docker-compose.local.yml up -d --build
./scripts/pull_models.sh
./scripts/ingest_local.sh
open http://localhost:3000

# Cloud production (S3 docs + OpenSearch vectors + GPU EC2)
docker compose -f docker-compose.aws.yml up -d --build
```

## Accessing the app without a private-network client (SSM port forward)

The cloud deployment sits in a private subnet with no public IP and no
inbound ports — normal user access flows through your organization's access
gateway (VPN, SDP, or similar). For administration or testing from a
workstation without that access, tunnel through AWS Systems Manager instead
(requires the AWS CLI, the Session Manager plugin, and IAM permission to
start sessions on the instance):

```bash
aws ssm start-session --target <instance-id> \
  --document-name AWS-StartPortForwardingSession \
  --parameters "portNumber=443,localPortNumber=8443"
```

Then browse to `https://localhost:8443` (accept the self-signed-certificate
warning). The tunnel is authenticated and audited by AWS SSM, opens nothing
inbound on the instance, and closes itself after ~20 minutes idle — re-run
the command to reconnect. Get the instance ID from your team's deployment
records or the EC2 console.

## Managing the knowledge base (cloud deployment)

The assistant's knowledge lives in S3: `s3://<your-bucket>/docs/`.
The vector index **mirrors that prefix automatically** — a systemd timer on the
GPU host re-ingests every 15 minutes, and ingestion is idempotent (only new or
changed content is embedded; chunks of deleted docs are purged).

### Add or update a document

```bash
aws s3 cp "My Runbook.pdf" s3://<your-bucket>/docs/
```

Overwriting an existing file with a new version is the update path — the old
version's stale chunks are removed on the next ingestion run.

### Remove a document

```bash
aws s3 rm "s3://<your-bucket>/docs/My Runbook.pdf"
```

Its chunks are purged from the vector index on the next ingestion run
(the pipeline's reconcile step).

### Need it reflected immediately?

Don't wait for the 15-minute timer — trigger ingestion manually:

```bash
# On the GPU host (SSM session):
bash /home/ubuntu/local-rag-assistant/scripts/ingest_now.sh

# Or from anywhere that can reach the app:
curl -sk -X POST https://<host>/api/ingest
```

Watch progress via `GET /api/health` — `chunks_indexed` updates as it runs.
Small documents index in seconds.

### Timer administration (GPU host)

```bash
systemctl list-timers 'rag-ingest*'         # status / next run
journalctl -u rag-ingest.service -n 20      # recent runs
INTERVAL=5min bash scripts/setup_ingest_timer.sh   # change the interval
```

## Supported document formats

PDF, DOCX, Markdown, and plain text. `scripts/to_markdown.py` converts
`.doc`/`.docx`/`.html` exports (e.g. from a wiki) to clean Markdown first if
needed.

## Repository layout

```
backend/     FastAPI RAG service (retrieval, ingestion, security, audit)
frontend/    React chat UI served by nginx (TLS in cloud deployment)
scripts/     Model pull, ingestion triggers, ingest-timer setup, doc conversion
k8s/         Stubs only — Docker Compose is the supported deployment
```
