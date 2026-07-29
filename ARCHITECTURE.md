# Architecture

## Purpose

Teams troubleshoot and operate their systems under time pressure, working
from a scattered set of runbooks, SOPs, and vendor docs. The Local RAG
Assistant turns that document library into an interactive colleague: users
ask operational questions and get step-by-step answers assembled **only from
approved documentation**, with the source documents displayed beside every
answer. The knowledge base is entirely configurable — whatever documents an
organization uploads become the assistant's domain of expertise.

Two constraints shape everything else:

1. **No data leaves the environment.** Inference runs on a local GPU
   (Ollama); the system never calls a commercial LLM API. Documents,
   questions, and answers stay inside the deployment boundary. This matters
   most in regulated or air-gapped environments, but it's a sound default
   anywhere sensitive internal documentation is involved.
2. **Answers must be grounded and auditable.** The model is confined to
   retrieved context — if the library doesn't cover a topic, the assistant
   says so rather than guessing. Every query is written to an append-only
   audit log.

## Traffic flow and data boundary

Every network flow in the system, end to end. The design goal is simple to
state and to verify: **no document, question, answer, embedding, or audit
record ever crosses the deployment's cloud-account boundary.**

```mermaid
flowchart TB
    ENG[User workstation]
    ADMIN[Administrator]

    subgraph CLOUD["Cloud account — data boundary"]
        subgraph VPC["VPC — private subnet (no public IP, no inbound ports)"]
            subgraph HOST["GPU EC2 host"]
                NGINX[nginx :443\nTLS termination]
                API[FastAPI backend :8000\nRAG pipeline + audit log]
                OLLAMA[Ollama :11434\nlocal chat + embedding models\nGPU-local inference]
                TIMER[systemd ingest timer]
            end
            OSVPCE[(OpenSearch domain\nVPC endpoint, IAM SigV4)]
        end
        S3[(S3 docs bucket\nencrypted,\npublic access blocked)]
        SSMEP[SSM regional endpoints]
    end

    ENG -- "1 · HTTPS via access gateway (VPN/SDP)" --> NGINX
    ADMIN -- "2 · SSM session / port-forward" --> SSMEP --> HOST
    NGINX -- "3 · /api/*" --> API
    NGINX -- "3 · /llm/*" --> OLLAMA
    API -- "4 · prompts + embeddings (never leaves host)" --> OLLAMA
    API -- "5 · k-NN + BM25 search, indexing" --> OSVPCE
    API -- "6 · list + fetch documents" --> S3
    TIMER -- "POST /ingest (localhost)" --> API
```

| # | Flow | Path | Leaves the host? | Leaves the cloud account? |
|---|---|---|---|---|
| 1 | User ↔ chat UI | Access gateway → nginx :443 (TLS) | — | **No** — the gateway terminates inside the deployment |
| 2 | Admin access | SSM Session Manager (outbound-only agent to regional SSM endpoints; no SSH, no inbound rules) | — | **No** — SSM endpoints stay in-region |
| 3 | UI ↔ backend / LLM | nginx reverse proxy, Docker bridge network | No — container-to-container on one host | No |
| 4 | Prompts, retrieved chunks, embeddings ↔ LLM | Backend → Ollama over the Docker bridge; inference on the local GPU | **No** — this is the flow that would go to a cloud AI API in a SaaS design; here it never leaves the machine | No |
| 5 | Vector search + indexing | Backend → OpenSearch **VPC endpoint**, IAM SigV4-signed, TLS | Yes — stays inside the VPC | **No** |
| 6 | Document fetch/list | Backend → S3 (regional endpoint), instance-role credentials, TLS | Yes — cloud provider backbone, same region | **No** |

**What this adds up to:** there is no flow on which a document, a question,
an answer, an embedding, or an audit record can reach the public internet.
Inference — the step that pushes every other AI assistant's data to a
third-party API — runs on the instance's own GPU (architecture rule A1:
cloud LLM clients are prohibited in this codebase). The vector index and the
document store are reached only over intra-VPC / intra-region cloud
endpoints with IAM-signed requests; no static credentials exist on the host.

The only internet egress the system ever performs is **one-time setup
traffic through the NAT gateway** — pulling public Docker base images and
open-weight model files from their registries during provisioning. That
traffic is inbound software, not outbound data: no real content exists on
the box yet, and nothing in the runtime path calls out afterward. If policy
requires, that path can be closed after provisioning (or replaced entirely
by pulling images from a private registry and shipping model files via S3).

### Defense in depth

| Layer | Control |
|---|---|
| Network reachability | Private subnet, no public IP, no inbound security-group rules; the access gateway is the sole user path, SSM the sole admin path |
| Transport | TLS at nginx (self-signed by default; drop your own certs into `./certs/`), TLS to S3/OpenSearch |
| Identity to cloud services | EC2 instance role + SigV4 — no secrets on disk |
| At rest | S3 bucket encrypted with public access blocked; OpenSearch domain encryption; model weights and index contain only approved-document derivatives |
| Application | Prompt-injection sanitizer and rate limiting on every request; append-only audit log (`logs/audit.jsonl`) recording who asked what and which chunks answered it |
| Inference | Local GPU only — no third-party AI processor, no model-provider data retention, nothing to opt out of |

## System components

| Component | Role |
|---|---|
| **frontend** (React + nginx) | Chat UI with streamed answers and source cards; nginx terminates TLS and proxies `/api/` to the backend and `/llm/` to Ollama (users can hit the model API directly from a browser). |
| **backend** (FastAPI) | The RAG pipeline: query sanitization, hybrid retrieval, prompt assembly, SSE streaming, ingestion, audit logging. |
| **Ollama** | Local inference. Swappable chat and embedding models via `LLM_MODEL`; vLLM is a drop-in alternative (`LLM_PROVIDER`). |
| **OpenSearch** (cloud) / **ChromaDB** (local dev) | Vector store behind a common abstraction (`backend/vectorstore/`). OpenSearch is reached over a VPC endpoint with IAM SigV4 — no credentials on disk. |
| **S3 docs bucket** | Source of truth for the knowledge base. The index mirrors it automatically (15-minute ingest timer + deletion reconcile). |

## The RAG pipeline

### Ingestion (S3 → index)

```
S3 object → extract text (PDF/DOCX/MD/TXT)
         → chunk: 600 tokens, 100 overlap
         → embed: local embedding model (768-dim)
         → store: OpenSearch k-NN (HNSW, cosine)
```

- **Idempotent:** chunk IDs are content hashes (sha256 of doc name + chunk
  text), so re-ingesting skips everything already indexed. The 15-minute
  timer costs nothing when there's nothing new.
- **Self-reconciling:** after each run, chunks whose source document no
  longer exists in S3 (or whose content changed) are purged. The index
  always mirrors the bucket. A zero-document listing skips reconcile as a
  safety guard — a transient S3 error can never wipe the index.

### Query (question → cited answer)

```
question → sanitizer (prompt-injection screen)
         → hybrid retrieval:  vector k-NN  +  BM25 keyword
         → reciprocal rank fusion → top-5 chunks over score threshold
         → system prompt (role, knowledge boundary, escalation rules) + chunks
         → local chat model, 8k context → SSE token stream
         → UI renders answer + source cards (doc name, chunk, score)
```

Hybrid retrieval is deliberate (vector-only misses exact identifiers like
part numbers and hostnames; BM25-only misses paraphrases). Retrieval ranks
*chunks*, not documents — a topic-specific question naturally draws all its
chunks from the most relevant document, and cross-document questions fuse
sources automatically as the library grows.

### Knowledge boundary

The system prompt confines the model to the retrieved context: answers come
only from approved documents; when context is insufficient the assistant
says "I don't have enough information in the current knowledge base" and
points at escalation paths (the relevant documentation owner or SME).
Citations are delivered as structured data alongside the token stream —
prose stays clean; the UI shows the receipts.

## Security posture

- **Zero cloud AI:** inference and embeddings run on the local GPU only.
- **Network:** the GPU host sits in a private subnet; an access gateway
  (VPN/SDP) is the user boundary. Administration is via SSM (no inbound SSH,
  no public IP).
- **App auth:** API-key auth with reader/engineer/admin roles exists in the
  codebase (`AUTH_ENABLED`, default on). Some deployments run with it off
  when a network-level access gateway is already the trust boundary — a
  planned OIDC integration restores per-user attribution without asking
  users to manage keys.
- **Audit:** every chat and ingest event is appended to `logs/audit.jsonl` —
  timestamp, role, query, and the exact source chunks used. Append-only.
- **Input screening:** prompt-injection sanitizer runs on every query;
  rate limiting per client.
- **Container hygiene:** backend runs as a non-root fixed-UID user; TLS
  terminates at nginx; secrets never live in images.

## Key architecture decisions

- **A1** — local LLM only; adding a cloud LLM client is prohibited.
- **A2/A3** — vector store and doc source are abstractions; deployment picks
  `chroma|opensearch` and `local|s3` via env.
- **A5** — hybrid retrieval always; never vector-only.
- **A6** — `num_ctx=8192` is set explicitly (Ollama's silent 2048 default
  truncates RAG context).
- **A8** — content-hash chunk IDs make ingestion idempotent.
- **A10** — 600/100 chunking is deliberate; don't "fix" it back to defaults.
