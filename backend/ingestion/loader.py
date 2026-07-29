"""Document loaders (A3) — DOC_SOURCE=local reads DOCS_DIR, DOC_SOURCE=s3
downloads from S3_BUCKET/S3_PREFIX. Both yield the same (name, text) tuples
so the rest of the pipeline is source-agnostic.

Supported formats: .pdf, .docx, .md, .txt
"""
import io
from collections.abc import Iterator
from pathlib import Path

from config import settings

SUPPORTED = {".pdf", ".docx", ".md", ".txt"}


def _extract_text(name: str, data: bytes) -> str:
    suffix = Path(name).suffix.lower()
    if suffix == ".pdf":
        from pypdf import PdfReader

        reader = PdfReader(io.BytesIO(data))
        return "\n\n".join(page.extract_text() or "" for page in reader.pages)
    if suffix == ".docx":
        import docx

        document = docx.Document(io.BytesIO(data))
        return "\n\n".join(p.text for p in document.paragraphs if p.text.strip())
    return data.decode("utf-8", errors="replace")


def _load_local() -> Iterator[tuple[str, str]]:
    docs_dir = Path(settings.docs_dir)
    for path in sorted(docs_dir.rglob("*")):
        if path.is_file() and path.suffix.lower() in SUPPORTED:
            yield path.name, _extract_text(path.name, path.read_bytes())


def _load_s3() -> Iterator[tuple[str, str]]:
    import boto3

    s3 = boto3.client("s3", region_name=settings.aws_region)
    paginator = s3.get_paginator("list_objects_v2")
    for page in paginator.paginate(Bucket=settings.s3_bucket, Prefix=settings.s3_prefix):
        for obj in page.get("Contents", []):
            key = obj["Key"]
            if Path(key).suffix.lower() not in SUPPORTED:
                continue
            body = s3.get_object(Bucket=settings.s3_bucket, Key=key)["Body"].read()
            yield Path(key).name, _extract_text(key, body)


def load_documents() -> Iterator[tuple[str, str]]:
    if settings.doc_source == "s3":
        return _load_s3()
    return _load_local()
