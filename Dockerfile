FROM node:22-bookworm-slim AS frontend
WORKDIR /build
COPY frontend/package*.json ./
RUN npm ci
COPY frontend/ ./
RUN npm run build

FROM python:3.12-slim
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 NEUROROUTE_V2_LIVE=0
WORKDIR /app
COPY requirements.txt requirements-v2.txt ./
RUN pip install --no-cache-dir -r requirements-v2.txt
COPY api/ api/
COPY benchmarks/ benchmarks/
COPY core/ core/
COPY evidence/ evidence/
COPY knowledge_base/ knowledge_base/
COPY tools/ tools/
COPY dashboard.py ./
COPY --from=frontend /build/dist/ frontend/dist/
USER 65532:65532
EXPOSE 8000
CMD ["python", "-m", "uvicorn", "api.main:app", "--host", "0.0.0.0", "--port", "8000", "--no-proxy-headers"]
