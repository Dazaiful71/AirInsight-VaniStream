# VaniStream web server image (Hugging Face Spaces, or any Docker host).
# Serves the API and web UI over the prebuilt index: news_store.db + faiss_index.bin must be present in the
# build context (they are not in git; see deploy/README.md). Audio is played from the publisher's original
# URLs unless output/audio/ is included. Ingestion and transcription are not part of this image.
FROM python:3.11-slim

ENV PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1 \
    HF_HOME=/app/.cache/huggingface \
    NLTK_DATA=/app/.cache/nltk_data

WORKDIR /app

# CPU-only PyTorch (about 200 MB instead of several GB for the CUDA build), then the server dependencies.
COPY requirements-server.txt .
RUN pip install --index-url https://download.pytorch.org/whl/cpu torch==2.12.0 \
 && pip install -r requirements-server.txt

# Bake the models into the image so a cold start does not download them.
RUN python -c "from sentence_transformers import SentenceTransformer; SentenceTransformer('all-MiniLM-L6-v2')" \
 && python -c "import nltk; nltk.download('punkt_tab', download_dir='/app/.cache/nltk_data', quiet=True)"

COPY . .

# Hugging Face Spaces runs containers as uid 1000; the app writes to the SQLite database (health checks,
# query log), so the files must belong to that user.
RUN useradd -m -u 1000 user && chown -R user:user /app
USER user

# Public-deployment defaults; override with Space variables / docker run -e.
ENV VANI_LOG_FILE= \
    VANI_PUBLIC_MODE=1 \
    VANI_TRUST_PROXY=1 \
    VANI_DATE_ANCHOR=corpus \
    PORT=7860

EXPOSE 7860
HEALTHCHECK --interval=60s --timeout=10s --start-period=120s CMD python -c "import urllib.request,os; urllib.request.urlopen(f'http://127.0.0.1:{os.environ.get(\"PORT\",\"7860\")}/health', timeout=8)"

# Exactly one worker: the FAISS index lives in process memory and writes are serialised by an in-process lock.
CMD ["sh", "-c", "exec uvicorn chatbot_api:app --host 0.0.0.0 --port ${PORT} --workers 1"]
