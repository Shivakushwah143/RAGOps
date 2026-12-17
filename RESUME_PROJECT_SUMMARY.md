# RAGOps Project Summary — Bitcot Python GenAI Backend Developer

## Project and status
**RAGOps — Local AI Reliability Workbench.** A single-user learning MVP for document-grounded question answering, retrieval experiments, and operational observability. Core app and tests are implemented; this is not a production deployment. Repository verification reports 12 tests passed and 1 skipped; real Qdrant integration and external AI/services remain unverified. No measured performance or quality benchmark result is recorded.

## Verified stack and architecture
- **Backend:** Python, FastAPI, Uvicorn, Pydantic, HTTPX; REST endpoints cover health, ingestion, retrieval, chat, feedback, events, and metrics.
- **RAG:** text-layer PDF/Markdown/TXT ingestion and overlapping word chunks; FastEmbed BGE-small ONNX embeddings; persistent local Qdrant by default; Python BM25, reciprocal-rank fusion, optional MiniLM ONNX reranking; Groq OpenAI-compatible chat completion for rewrite and grounded answers. Citations are syntax checked and the system abstains on missing/invalid evidence. Offline extractive fallback is explicitly not LLM generation.
- **Data/operations:** SQLite request metadata and feedback, bounded in-process exact cache, OpenTelemetry traces, Prometheus metrics, Grafana dashboards/alerts. Optional Docker Compose Qdrant server and monitoring services. React/Tailwind UI.
- **Workflow:** UI/API accepts documents → chunks and embeds → indexes in Qdrant; query optionally rewrites through Groq → sparse/dense/hybrid retrieval → optional rerank → bounded context → Groq generation or extractive fallback → citation validation/abstention → response, trace, metrics, and feedback.

## Features and engineering evidence
Implemented: upload validation, duplicate detection/deletion, source filters, three retrieval strategies, cache invalidation on corpus revision, bounded provider retries, simulated failure modes, feedback labels, tiny synthetic Naive Bayes intent classification, and evaluation/monitoring scripts. Tests use fake embeddings/vector adapters and verify core behavior, not real model/provider behavior. Golden benchmark script measures source hit rate@K, MRR and p95 latency over 16 synthetic questions, with a configured hybrid hit-rate gate of 0.75; no actual run result is included. Ragas and Evidently workflows exist but are unverified. Langfuse replay is a separate optional workflow and unverified.

## Role alignment
**Strong evidence:** Python backend, FastAPI, LLM API integration, RAG, vector search (Qdrant), retrieval evaluation, Docker configuration, AWS-target-relevant deployment fundamentals only by transfer (no AWS integration evidenced), and Git as repository workflow. **Partial/absent:** AI agents, LangGraph, MCP, LangChain, PostgreSQL, and AWS services are not evidenced in application code/configuration. SQLite is used instead of PostgreSQL. Avoid claiming production scale, agent orchestration, or measured gains.

## Resume bullets
- Built a Python/FastAPI RAG backend that ingests PDF, Markdown, and text documents, indexes ONNX embeddings in Qdrant, and serves hybrid BM25/vector retrieval with reciprocal-rank fusion and optional reranking.
- Integrated Groq LLM APIs for query rewriting and evidence-grounded answers, adding bounded retries, source citations, abstention checks, and a local extractive fallback.
- Added reproducible retrieval evaluation and backend observability with a 16-question golden benchmark, OpenTelemetry traces, Prometheus/Grafana, Docker Compose, and tests for core retrieval and API flows.

## Supporting paths
`ragops-platform/README.md`, `VERIFICATION.md`, `requirements.txt`, `app/main.py`, `app/retrieval.py`, `app/llm.py`, `app/telemetry.py`, `app/intent.py`, `tests/test_core.py`, `tests/test_qdrant_optional.py`, `scripts/benchmark.py`, `scripts/ragas_eval.py`, `Dockerfile`, `compose.yaml`, `monitoring/`.
