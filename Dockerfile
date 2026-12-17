FROM node:22-alpine AS ui
WORKDIR /ui
COPY frontend/package.json frontend/package-lock.json ./
RUN npm ci --no-audit --no-fund
COPY frontend/ ./
RUN npm run build
FROM python:3.11-slim
WORKDIR /app
ENV PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1 RAGOPS_DATA=/app/runtime OMP_NUM_THREADS=2 OPENBLAS_NUM_THREADS=2
COPY requirements.txt ./
RUN pip install --no-cache-dir -r requirements.txt
COPY app ./app
COPY data ./data
COPY scripts ./scripts
COPY evaluation ./evaluation
COPY --from=ui /ui/dist ./frontend/dist
RUN groupadd -g 10001 ragops && useradd -u 10001 -g ragops -m ragops && mkdir -p /app/runtime && chown -R ragops:ragops /app/runtime
USER 10001:10001
EXPOSE 8000
CMD ["uvicorn","app.main:app","--host","0.0.0.0","--port","8000","--workers","1"]
