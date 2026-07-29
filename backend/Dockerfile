FROM python:3.11-slim

# non-root user — Zero Trust: least privilege in the container too.
# Fixed UID so bind-mounted dirs (./logs) can be chowned deterministically on Linux hosts.
RUN groupadd -r -g 10001 rag && useradd -r -u 10001 -g rag rag

WORKDIR /app

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY . .

RUN mkdir -p /app/logs /app/chroma_data /app/data/docs \
    && chown -R rag:rag /app

USER rag

EXPOSE 8000

CMD ["uvicorn", "main:app", "--host", "0.0.0.0", "--port", "8000"]
