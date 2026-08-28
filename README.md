# Local RAG Assistant

An AI operational assistant for teams managing their own internal documentation — runbooks, SOPs, policies, whatever your library covers. Users ask questions in a chat UI; the assistant answers from an approved documentation library with every answer backed by source citations — it never answers from general model knowledge, and it never calls a cloud LLM API.

- **Purpose, design, traffic flow, and data boundary:** [ARCHITECTURE.md](ARCHITECTURE.md)
- **Deployment guide, diagram, and costs:** [DEPLOYMENT.md](DEPLOYMENT.md)

## Local deployment (Mac, Ollama)

Everything runs in Docker — no cloud account needed. This is the "before
AWS" path: Ollama for inference, ChromaDB for the vector store, documents
read straight from a local folder.

1. **Configure environment**

   ```bash
   cp .env.example .env
   ```

   The defaults work out of the box for local dev (`VECTOR_STORE=chroma`,
   `DOC_SOURCE=local`, dev API key `dev-key:admin`). Edit `.env` if you want
   a different chat/embedding model (`LLM_MODEL`, `EMBED_MODEL`).

2. **Build and start the stack**

   ```bash
   docker compose -f docker-compose.local.yml up -d --build
   ```

   This starts four containers: Ollama, ChromaDB, the FastAPI backend, and
   the React frontend.

3. **Pull the models into Ollama**

   ```bash
   ./scripts/pull_models.sh
   ```

   One-time download (a few GB, depending on the model).

4. **Add documents and ingest them**

   ```bash
   cp your-runbook.pdf data/docs/
   ./scripts/ingest_local.sh
   ```

   Check `curl http://localhost:8000/health` — `chunks_indexed` should be
   greater than 0 once ingestion finishes.

5. **Open the UI**

   ```bash
   open http://localhost:3000
   ```

   Ask a question about one of your ingested documents; the answer should
   come back with a source card citing the document.

To stop everything: `docker compose -f docker-compose.local.yml down` (add
`-v` to also wipe the Ollama model cache and vector store).

## Cloud deployment

Once you've validated the assistant locally, `docker-compose.aws.yml` moves
documents to S3 and the vector store to OpenSearch, for a GPU EC2 host in a
private subnet. See [DEPLOYMENT.md](DEPLOYMENT.md) for the full walkthrough.

```bash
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
test

```
backend/     FastAPI RAG service (retrieval, ingestion, security, audit)
frontend/    React chat UI served by nginx (TLS in cloud deployment)
scripts/     Model pull, ingestion triggers, ingest-timer setup, doc conversion
k8s/         Stubs only — Docker Compose is the supported deployment
```
