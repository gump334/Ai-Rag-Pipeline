"""Ingestion orchestrator: load → chunk → embed → store.

Runs as a one-shot process (`python -m ingestion.pipeline`) so a backend
restart cannot lose the job — never as a FastAPI BackgroundTask.
Idempotent: chunks whose content hash already exists are skipped before
embedding, so re-runs only pay for new/changed content (A8). A reconcile
pass then removes chunks whose source doc was deleted or re-chunked, so the
index always mirrors the doc source.
"""
import sys
import time

from ingestion.chunker import chunk_document
from ingestion.embedder import embed_chunks
from ingestion.loader import load_documents
from vectorstore import get_vector_store


def run() -> None:
    store = get_vector_store()
    if not store.ping():
        print("ERROR: vector store unreachable", file=sys.stderr)
        sys.exit(1)

    total_docs = total_new = total_skipped = 0
    expected_ids: set[str] = set()
    started = time.time()

    for doc_name, text in load_documents():
        total_docs += 1
        chunks = chunk_document(doc_name, text)
        expected_ids.update(c.id for c in chunks)
        new_chunks = [c for c in chunks if not store.has(c.id)]
        total_skipped += len(chunks) - len(new_chunks)
        if not new_chunks:
            print(f"  {doc_name}: {len(chunks)} chunks, all up to date")
            continue
        embed_chunks(new_chunks)
        added = store.add(new_chunks)
        total_new += added
        print(f"  {doc_name}: {added} new chunks embedded and stored")

    # Reconcile: purge chunks whose source doc was deleted or re-chunked.
    # Skipped when the source yields zero docs — an empty listing is
    # indistinguishable from a misconfigured source, and wiping the whole
    # index must never be a side effect of that.
    total_removed = 0
    if total_docs:
        stale = [c.id for c in store.all_texts() if c.id not in expected_ids]
        if stale:
            total_removed = store.delete(stale)
            print(f"  reconcile: removed {total_removed} stale chunks")
    else:
        print("  reconcile skipped: source returned no documents")

    elapsed = time.time() - started
    print(
        f"\nIngestion complete: {total_docs} docs, {total_new} new chunks, "
        f"{total_skipped} skipped (already indexed), {total_removed} stale removed, "
        f"{elapsed:.1f}s. Store now holds {store.count()} chunks."
    )


if __name__ == "__main__":
    run()
