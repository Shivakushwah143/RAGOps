# RAGOps — Local AI Reliability Workbench

Advanced retrieval experiments, Groq generation, local model inference for embeddings/reranking, and operational observability in a single resume project. Built for an 8 GB RAM laptop and 512 GB storage. **This is a local single-user learning MVP, not a production deployment.** See `VERIFICATION.md` for exact test scope.

## Quick start (recommended: native, no Docker for core)

Requirements: Python 3.11 or 3.12 (avoid 3.13 for dependency compatibility), Node.js 22 LTS, Git optional. Initial pip/npm/model downloads need internet and may take longer than an hour. Groq is the only external AI inference endpoint. Initial model downloads are from upstream model repositories, not hosted inference. Use approved/public or synthetic data; Groq receives question and selected context.

**Windows PowerShell**, from the extracted `ragops-platform` directory:

```powershell
py -3.11 -m venv .venv
Copy-Item .env.example .env
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
npm --prefix frontend install --no-audit --no-fund
npm --prefix frontend run build
# Optional: edit .env in your editor, add GROQ_API_KEY and ENABLE_FAULTS=true
.\.venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8000 --workers 1
```

**Linux/macOS:**

```bash
python3.11 -m venv .venv
cp .env.example .env
.venv/bin/python -m pip install -r requirements.txt
npm --prefix frontend install --no-audit --no-fund
npm --prefix frontend run build
.venv/bin/python -m uvicorn app.main:app --host 127.0.0.1 --port 8000 --workers 1
```

Do not overwrite `.env` on subsequent starts. Open http://127.0.0.1:8000. Click **Index starter runbooks** (downloads BGE-small on first use), ask a question, then inspect citations and traces. The initial offline **extractive baseline** just returns a passage, not an LLM answer. Set `GROQ_API_KEY` to use actual Groq generation; set `ALLOW_EXTRACTIVE=false` to require the key. Get a key at https://console.groq.com/keys and never share it or commit it. Restart Uvicorn after changes. Default GPT-OSS models may be changed if unavailable in your Groq account.

For frontend development only, run `npm --prefix frontend run dev` with native API running and open localhost:5173. For RAM efficiency, prefer the built frontend served by FastAPI: no persistent Node process. Do not run a second API instance: embedded Qdrant locks its storage folder.

## Architecture

```mermaid
flowchart TD
  UI[React + Tailwind] --> API[FastAPI]
  API --> ING[PDF/text/Markdown ingestion]
  ING --> EMB[FastEmbed BGE-small ONNX]
  EMB --> Q[Persistent local Qdrant]
  API --> R[Query rewrite via Groq - optional]
  R --> D[Dense search / Qdrant]
  R --> B[Local BM25]
  D --> F[RRF fusion]
  B --> F
  F --> X[Optional MiniLM ONNX reranker]
  X --> G[Groq generation]
  G --> V[Citation validation / abstention]
  V --> UI
  API --> O[OpenTelemetry local JSON + OTLP protobuf]
  O --> LF[Local Langfuse replay - separate session]
  API --> P[Prometheus metrics]
  P --> GF[Grafana dashboard and Prometheus alerts]
  API --> DB[SQLite request features / feedback]
  DB --> E[Evidently drift report]
  API --> RA[Ragas / retrieval experiments]
  RA --> CI[Release quality gate]
```

### Features
- PDF (text layer only), Markdown and TXT ingestion, page metadata, configurable overlapping word chunks, duplicate detection and document deletion. Maximum 5 MiB per upload, 100 PDF pages, 5,000 total chunks. No OCR. Chunk sizes measured in **words**, not tokenizer tokens; long words can cause model truncation.
- Actual Qdrant client persistent local mode by default; optional local server mode. Local ONNX BGE-small dense embeddings; BM25 corpus lexical scoring in Python; reciprocal rank fusion; optional local MiniLM cross-encoder reranker. No PyTorch runtime in core, no remote embedding service.
- Groq query rewriting, bounded context, citations with source/page/chunk, document filter, bounded retries, prompt injection mitigation (not a guarantee), explicit abstention when evidence missing or references invalid. Dense retrieval may still return irrelevant passages; offline extractive baseline is not a quality model. Citation validation is syntactic, not semantic.
- Bounded process-local exact cache (64 responses), corpus revision invalidation. No semantic cache, shared sessions or multi-tenancy. Conversation history is browser state only, used for opt-in query rewriting. SQLite stores redacted request metadata and feedback, not prompt text by default.
- React pages: Knowledge Chat, Documents, Experiment Lab, Evaluation artifacts, Monitoring, Trace Explorer, Incident Lab. The experiment lab compares actual results, not fabricated scores. Evaluation jobs run in terminal to conserve RAM.
- Traditional ML: tiny multinomial Naive Bayes intent classifier with synthetic training examples; predicted intent logged. Evidently monitors query features and predicted intent drift. Manually label intent with `POST /api/feedback/{id}` and run `scripts.intent_eval` for delayed-label F1. Feedback field stores the latest label only. This is not a trained enterprise classifier or accuracy claim.

## Optional monitoring stack (Docker)

Stop native API first (Ctrl+C), ensure `.env` exists, then from root:

```bash
docker compose --profile monitor up -d --build
```

- API/UI: http://localhost:8000; Swagger: http://localhost:8000/docs
- Prometheus: http://localhost:9090; Grafana: http://localhost:3001 (admin / `GRAFANA_PASSWORD` in `.env`; change password).
- Dashboard: RAGOps · Reliability (10 panels). Prometheus scrapes API process/request/stage metrics. Alert rules on high latency/error rate/target down. No notification delivery configured; view alerts in Prometheus.
- The optional Qdrant server profile is not needed. To use it: set `QDRANT_URL=http://qdrant:6333` in `.env`, then `docker compose --profile server --profile monitor up -d --build`. This is a separate collection; re-seed it. For embedded mode remove that env value. Both modes are local; never run embedded access against a different process using the same directory.
- To reduce memory: `docker compose --profile monitor stop grafana prometheus`. Stop all before Langfuse: `docker compose --profile monitor --profile server stop`. Never use `down -v` unless intentionally deleting data.

Container memory ceilings (not measurements): API 1.8 GB, Prometheus 256 MB, Grafana 384 MB, optional server 512 MB. Docker Desktop VM overhead and builds are additional. Start with native core; measure working set in Task Manager. If using WSL2, configure a conservative Docker/WSL memory limit and leave RAM for the OS. Do not assume full stack fits 8 GB.

## One-hour demo sequence (after initial dependencies/model download)

| Minutes | Action |
| --- | --- |
| 0–10 | Start native core; seed documents; ask with Groq configured |
| 10–20 | Compare sparse/dense/hybrid/reranked retrieval on the same question |
| 20–30 | Generate traffic; inspect local nested OTel traces, metrics and cache |
| 30–40 | Run golden benchmark; verify regression gate rejects bad retrieval |
| 40–50 | Run selected Ragas or Evidently job separately; inspect reports |
| 50–60 | Capture actual screenshots, README results, resume bullets |

Langfuse setup and Docker image pulls are separate and may exceed the hour. On an 8 GB machine, run Langfuse after stopping the application, using `langfuse/README.md`. Full Langfuse includes Redis, PostgreSQL, ClickHouse and object storage. The app itself deliberately uses SQLite and an in-process cache instead of dedicated PostgreSQL/Redis. No hosted Langfuse service. If local Langfuse cannot run, use the built-in real trace explorer and list Langfuse integration as unverified.

## Evaluation and monitoring workflows

Use the Python interpreter from your core venv for the following. On Windows substitute `.venv\Scripts\python.exe`; on Linux `.venv/bin/python`. API must be running for traffic/benchmark and Ragas. Seed starter runbooks first and enable faults only for local demos.

```bash
python -m scripts.traffic --count 10
python -m scripts.benchmark --no-rerank
python -m scripts.benchmark
python -m scripts.benchmark --fault bad_retrieval --no-rerank
python -m scripts.traffic --count 8 --fault provider_error
python -m scripts.replay_langfuse --dry-run
```

Benchmark uses 16 synthetic labeled questions and measures **source hit rate@K**, MRR and p95 latency. Source-level metric is not a chunk-level recall or faithfulness score. Predeclared hybrid-without-rerank gate requires ≥0.75 hit rate; this is a teaching threshold, not production standard. The fault benchmark should return exit code 2. Reranking may or may not improve results. Store actual reports in `runtime/reports`, not example numbers. CI tests core and builds frontend; manually dispatched integration workflow exercises real Qdrant/FastEmbed and regression gate. No production CD.

**Heavy evaluation tools — separate venv, run one job at a time.**

```powershell
py -3.11 -m venv .venv-eval
.\.venv-eval\Scripts\python.exe -m pip install -r requirements-eval.txt
.\.venv-eval\Scripts\python.exe -m scripts.ragas_eval --limit 3
# Stop API / Docker if RAM is tight before this independent drift job:
.\.venv-eval\Scripts\python.exe -m scripts.drift
```

Linux/macOS use `python3.11 -m venv .venv-eval` and `.venv-eval/bin/python`.
Ragas uses an OpenAI-compatible **Groq** endpoint and the configured judge model, no OpenAI key or hosted Ragas. It evaluates faithfulness and factual correctness; semantic calls may consume significant quota even for 3 cases. Do not run with sensitive docs. Ragas judge compatibility/rate limits are unverified; if an error occurs, inspect Groq quota/model and retain the deterministic benchmark as separate evidence. Evidently default report is a clearly marked synthetic distribution shift. `python -m scripts.drift --real` compares chronological halves of at least 40 normal hybrid requests; inspect confounding changes. Drift does not prove accuracy loss. Reports appear in UI's Evaluation page (HTML sandboxed; open local file directly if resources fail to load).

For Langfuse, see `langfuse/README.md`. Trace spool keeps 2,000 spans; default no prompt/context capture. Use `TRACE_CONTENT=true` only with public data. The local replay is asynchronous ingestion, not a live connection. Prompts in telemetry and judge reports can contain text; do not commit runtime artifacts containing secrets.

## Verification and interviews

```bash
python -m pip install pytest
python -m pytest -q
```

Core tests use explicit fake embedding and vector adapters; they do not validate real Qdrant or Groq. See `VERIFICATION.md`. On your laptop run the actual benchmark, Ragas, Evidently and Langfuse replay before claiming those tools on a resume. Use measured numbers only. This project is designed to explain hybrid retrieval, RRF, reranking, evaluation, observability, drift, retries, cache invalidation and quality gates.

### Resume bullets (after successful local verification)
- Built a local-first advanced RAG platform using FastAPI, React, Tailwind, Qdrant, ONNX embeddings, BM25, RRF, reranking and Groq inference.
- Instrumented AI workflows using OpenTelemetry, Prometheus and Grafana; captured nested traces for local Langfuse replay and simulated provider/retrieval failures.
- Implemented reproducible retrieval evaluation, Ragas-based semantic scoring and Evidently drift analysis with regression gates and automated tests.

## Security / limitations

Loopback-only local demo; no authentication, tenant isolation, HTTPS, production backups, distributed workers, real PII redaction, or guaranteed prompt-injection defense. Treat the user, document and model outputs as untrusted. Never bind the development API to a public address. Do not use with private documents unless you have authorization to send selected text to Groq. Evaluation jobs run locally, but semantic judge inputs go to Groq. No actual runtime memory measurements or full end-to-end verification available in the authoring environment. Dependency ranges are compatibility targets, not a fully locked environment; once installed, capture `pip freeze` and `package-lock.json` for reproducibility.

### Optional MLflow experiment tracking
If you also want MLflow from the earlier roadmap, install `mlflow-skinny` in the evaluation venv and run `python -m scripts.mlflow_export` after the retrieval benchmark. This writes actual benchmark parameters and metrics to `runtime/mlruns` without a persistent server. It is optional and unverified here. Redis/PostgreSQL are not required by the core application; they are part of the separate upstream Langfuse stack.

### Restricted production demo
Use `docker compose -f compose.production.yaml` (standalone, not merged with the local compose). Set `DEMO_DOMAIN` to a DNS name pointing at the VPS and `DEMO_PASSWORD_HASH` to a Caddy bcrypt hash in single quotes in `.env` (preserves dollar signs). Generate it interactively with `docker run --rm -it caddy:2.10-alpine caddy hash-password`. Set GROQ_API_KEY. Only share the demo password with trusted reviewers: all authenticated users have administrative access. The production volume starts empty; use the UI seed action. Existing local Linux bind mounts may require ownership adjustment to UID 10001 after the non-root Docker change; do not change ownership of unrelated files. Production uses a separate named volume. Do not publish the API port. Back up the named volume with the API stopped. The global request limit is 12 chat/retrieve requests per minute, with at most two active requests, not a daily token budget. Keep Groq quota controls enabled. Monitoring and evaluation services are not started by this production compose.
