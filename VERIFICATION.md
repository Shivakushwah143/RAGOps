# Verification report

Executed in the authoring container (Python 3.13.5, Node 22.16.0) using preinstalled packages:

- `python -m pytest -q --disable-warnings`: 12 passed, 1 skipped (real Qdrant persistence test; dependency not installed).
- Python compilation: passed for app and scripts.
- JavaScript/JSX syntax parsing via TypeScript compiler parser: passed for main JSX and three frontend config files. This is syntax parsing only, not Vite build or browser testing.
- All included JSON/YAML files parsed successfully. This does not prove Docker Compose schema or PromQL correctness.
- Tests cover chunk overlap, actual BM25 and RRF math, upload/deduplication/deletion, three retrieval routes with fake embeddings/vector adapter, citation IDs, nested real OpenTelemetry spans, cache invalidation, injected failures, source filtering, input validation, feedback and seed ingestion. No actual Qdrant queries, downloaded ONNX models or Groq API calls ran in the authoring environment.

## Not verified
- Dependency installation (pip index returned no package versions for qdrant-client; offline npm cache lacked Vite React plugin).
- Frontend build, browser layout, real Qdrant and FastEmbed, reranking quality, Groq credentials/inference, Ragas semantic scoring, Evidently report generation, Docker images/Compose startup, Prometheus/Grafana scraping/alerts, Langfuse local replay and optional MLflow logging.
- No measured performance, RAM usage or real AI quality benchmarks. Memory ceilings in Compose are configuration choices, not measurements.

## Local acceptance checklist
1. Run native setup and seed the corpus. Verify documents persist after restarting the API.
2. Ask a real Groq question and inspect source citations; check the UI labels mode `groq` rather than `extractive`.
3. Run four retrieval configurations and record benchmark outputs; confirm injected failure exits 2.
4. Check nested traces and `/metrics`; generate normal and failing requests and inspect Grafana + Prometheus when enabled.
5. Run Ragas with a few cases and Evidently in a separate environment. Check report contents, not just file creation.
6. Stop other services and attempt local Langfuse setup and OTLP replay. If insufficient memory, mark Langfuse as not verified and keep the built-in trace explorer.
7. Record working-set RAM, actual screenshots, metrics and limitations before using resume claims.
