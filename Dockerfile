# CaseGraph AI: API + UI in one image. OCR uses Tesseract (ron+eng) inside the container.
FROM node:22-slim AS ui
WORKDIR /ui
COPY frontend/package*.json ./
RUN npm ci
COPY frontend/ ./
RUN npm run build

# zxing-cpp (QR codes on signed documents) has no prebuilt wheel for Linux on ARM (Docker on Apple Silicon): build it
# here, with a compiler that does not reach the final image. On x86 this only downloads the published wheel.
FROM python:3.12-slim AS wheels
RUN apt-get update && apt-get install -y --no-install-recommends build-essential cmake && rm -rf /var/lib/apt/lists/*
RUN pip wheel --no-cache-dir --wheel-dir /wheels "zxing-cpp>=2.2,<3"

FROM python:3.12-slim
RUN apt-get update && apt-get install -y --no-install-recommends tesseract-ocr tesseract-ocr-ron tesseract-ocr-eng fonts-dejavu-core \
    && rm -rf /var/lib/apt/lists/*
RUN useradd --create-home --uid 10001 casegraph
WORKDIR /app
COPY pyproject.toml README.md ./
COPY src/ src/
COPY --from=wheels /wheels /wheels
RUN pip install --no-cache-dir --find-links /wheels -e . && rm -rf /wheels
COPY config/ config/
COPY --from=ui /ui/dist frontend/dist
RUN mkdir -p data reports replay && chown -R casegraph /app
USER casegraph
ENV CASEGRAPH_AUTH=1 CASEGRAPH_LLM_MODE=off CASEGRAPH_BUDGET_USD=0 PYTHONUNBUFFERED=1
EXPOSE 8000
HEALTHCHECK --interval=30s --timeout=5s CMD python -c "import urllib.request;urllib.request.urlopen('http://localhost:8000/api/health')"
CMD ["uvicorn", "casegraph.api:app", "--host", "0.0.0.0", "--port", "8000", "--app-dir", "src"]
