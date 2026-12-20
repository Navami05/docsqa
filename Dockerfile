FROM python:3.12-slim

ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    PIP_NO_CACHE_DIR=1 \
    HF_HOME=/app/.cache/huggingface \
    STREAMLIT_BROWSER_GATHER_USAGE_STATS=false

RUN useradd --create-home --uid 1000 app
WORKDIR /app

# CPU-only PyTorch first, so sentence-transformers doesn't pull the much larger GPU build.
RUN pip install torch --index-url https://download.pytorch.org/whl/cpu

COPY requirements.txt requirements-ml.txt requirements-ui.txt ./
RUN pip install -r requirements.txt -r requirements-ml.txt -r requirements-ui.txt

# Bake the embedding model into the image so the first upload isn't slow.
RUN python -c "from sentence_transformers import SentenceTransformer; SentenceTransformer('sentence-transformers/all-MiniLM-L6-v2')"

COPY app ./app
COPY frontend ./frontend
RUN mkdir -p /app/data && chown -R app:app /app
USER app

EXPOSE 8000 8501
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]