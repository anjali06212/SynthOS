from pathlib import Path

from evals.run_evals import GOLDEN_SET_PATH, run_evaluation


def test_eval_runner_passes_release_gate(tmp_path: Path):
    out_file = tmp_path / "report.json"
    report = run_evaluation(golden_path=GOLDEN_SET_PATH, output_path=out_file)

    assert out_file.exists()
    assert 25 <= report["total_cases"] <= 30
    assert report["metrics"]["avg_faithfulness"] >= report["thresholds"]["faithfulness"]
    assert report["metrics"]["avg_context_recall"] >= report["thresholds"]["context_recall"]
    assert report["metrics"]["avg_citation_accuracy"] >= report["thresholds"]["citation_accuracy"]
    assert report["release_gate_passed"] is True
