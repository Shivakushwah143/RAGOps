import hashlib
import json
from pathlib import Path
import mlflow
from mlflow import MlflowClient
root = Path("runtime").resolve()
reports = root / "reports"
artifacts = root / "mlflow-artifacts"
artifacts.mkdir(parents=True, exist_ok=True)
mlflow.set_tracking_uri("sqlite:///runtime/mlflow.db")
client = MlflowClient()
def read(name):
    return json.loads(
        (reports / name).read_text(encoding="utf-8-sig")
    )
def record(experiment, name, params, metrics, files):
    exp = client.get_experiment_by_name(experiment)
    if exp is None:
        exp_id = client.create_experiment(
            experiment,
            artifact_location=(artifacts / experiment).as_uri()
        )
    else:
        exp_id = exp.experiment_id
    digest = hashlib.sha256(name.encode())
    for file in files:
        digest.update((reports / file).read_bytes())
    key = digest.hexdigest()
    existing = client.search_runs(
        [exp_id],
        filter_string=f"tags.report_hash = '{key}'"
    )
    if any(r.info.status == "FINISHED" for r in existing):
        print("Already imported:", name)
        return
    with mlflow.start_run(
        experiment_id=exp_id,
        run_name=name
    ):
        mlflow.set_tag("report_hash", key)
        mlflow.log_params(params)
        mlflow.log_metrics(metrics)
        for file in files:
            mlflow.log_artifact(str(reports / file))
        print("Recorded:", name)
for file, scenario in [
    ("benchmark.json", "baseline"),
    ("benchmark-fault.json", "fault")
]:
    data = read(file)
    for c in data["configurations"]:
        record(
            "ragops-retrieval",
            f"{scenario}-{c['strategy']}-rerank-{c['rerank']}",
            {
                "scenario": scenario,
                "strategy": c["strategy"],
                "rerank": c["rerank"],
                "top_k": data["top_k"],
                "questions": len(c["cases"])
            },
            {
                "hit_rate": c["hit_rate"],
                "mrr": c["mrr"],
                "p95_ms": c["p95_ms"],
                "experiment_gate_passed": int(data["gate_passed"])
            },
            [file]
        )
ragas = read("ragas.json")
record(
    "ragops-semantic-evaluation",
    "groq-ragas-baseline",
    {
        "judge": str(ragas.get("judge", "unknown")),
        "questions": len(ragas["cases"])
    },
    {
        "faithfulness": ragas["faithfulness"],
        "factual_correctness": ragas["factual_correctness"],
        "faithfulness_gate_passed": int(ragas["gate_passed"])
    },
    ["ragas.json"]
)
drift = read("drift-info.json")
record(
    "ragops-drift-monitoring",
    "synthetic-drift",
    {"mode": drift["mode"]},
    {
        "reference_rows": drift["reference_rows"],
        "current_rows": drift["current_rows"]
    },
    ["drift-info.json", "drift.html"]
)
print("\n=== Experiment verification ===")
for exp in client.search_experiments():
    if exp.name.startswith("ragops-"):
        runs = client.search_runs([exp.experiment_id])
        print(f"{exp.name}: {len(runs)} runs")
print("All reports imported successfully.")
