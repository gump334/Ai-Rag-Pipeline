# Kubernetes manifests (future upgrade path)

**Status: skeleton stubs — not the active deployment path.** Docker Compose
(`docker-compose.gpu.yml`) is the supported production deployment. These
manifests capture the shape of a future K8s migration; they will need image
registry references, resource tuning, Secrets, and an Ingress before use.

Apply order: `namespace.yaml` → `configmap.yaml` → `ollama.yaml` →
`chromadb.yaml` → `backend.yaml` → `frontend.yaml`
