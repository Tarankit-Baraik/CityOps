"""Extra evaluations that reuse the project's own functions (no changes to src/).

  python evals/run_extra.py assistant [--mode keyword|gemini]  # original 50 vs questions added later
  python evals/run_extra.py textclf                            # saved model on handwritten + LLM-written sets
  python evals/run_extra.py ablation                           # retrain variants in memory, model file untouched
  python evals/run_extra.py rag-split                          # held-out RAG: original 128 vs added rows
  python evals/run_extra.py duration-agency                    # duration error per agency; NYPD-only refit

Writes reports/assistant_split_<mode>.json, reports/textclf_eval_llm.json, reports/textclf_ablation.json,
reports/rag_heldout_split.json, reports/duration_by_agency.json.
"""

import argparse
import json
import random
import sys
import tempfile
from datetime import date
from pathlib import Path

import duckdb
import joblib

from cityops import assistant, config, rag, textclf

LLM_SET = Path("evals/llm_complaints.csv")  # written by an LLM: NOT the trusted set (see evals/README.md)


def _write(name: str, report: dict) -> None:
    config.REPORTS_DIR.mkdir(parents=True, exist_ok=True)
    (config.REPORTS_DIR / f"{name}.json").write_text(json.dumps(report, indent=2))
    print(json.dumps({k: v for k, v in report.items() if k != "failures"}, indent=2))


def assistant_split(mode: str) -> None:
    rows = [json.loads(line) for line in assistant.GOLDEN.read_text(encoding="utf-8").splitlines() if line.strip()]
    out, golden = {}, assistant.GOLDEN
    with tempfile.TemporaryDirectory() as d:  # removed even if a Gemini call fails mid-run
        tmp = Path(d) / "golden_part.jsonl"
        try:
            for name, part in (("original", [r for r in rows if "added" not in r]),
                               ("added", [r for r in rows if "added" in r]), ("all", rows)):
                tmp.write_text("".join(json.dumps(r) + "\n" for r in part), encoding="utf-8")
                assistant.GOLDEN = tmp  # evaluate() reads the module constant
                with duckdb.connect(str(config.DB_PATH), read_only=True) as con:
                    rep = assistant.evaluate(mode, con)
                out[name] = {k: rep[k] for k in ("questions", "tool_accuracy", "tool_and_args_accuracy",
                                                 "abstained_when_should", "wrongly_abstained")}
                if name == "added":
                    out["added_failures"] = rep["failures"]
        finally:
            assistant.GOLDEN = golden
    _write(f"assistant_split_{mode}", {"mode": mode, **out})


def _model() -> dict:
    return joblib.load(config.MODELS_DIR / f"{textclf.MODEL_VERSION}.joblib")


def textclf_sets() -> None:
    model = _model()
    _write("textclf_eval_llm", {
        "model": model["version"], "trained_on": model["sources"],
        "handwritten_trusted": textclf.evaluate(model, textclf.read_csv(textclf.HANDWRITTEN)),
        "llm_written_untrusted": textclf.evaluate(model, textclf.read_csv(LLM_SET)),
        "note": "llm_written_untrusted was written by an LLM, like the training text, so it likely scores higher "
                "than real resident text; trust handwritten_trusted."})


def ablation(seed: int = 42) -> None:
    classes = json.loads((textclf.SYNTH_DIR / "classes.json").read_text())
    agency_of = {c["complaint_type"]: c["agency"] for c in classes}
    data = {s: textclf.read_csv(textclf.SYNTH_DIR / f"{s}.csv") for s in ("template", "gemini")}
    data["template_x2"] = textclf.generate_templates(classes, 400, seed=7)  # twice the default per class
    variants = {"template": ["template"], "gemini": ["gemini"], "template+gemini (production)": ["template", "gemini"],
                "template_x2+gemini": ["template_x2", "gemini"]}
    hand, llm_rows = textclf.read_csv(textclf.HANDWRITTEN), textclf.read_csv(LLM_SET)
    out = {}
    for name, sources in variants.items():
        rows = [r for s in sources for r in data[s]]
        random.Random(seed).shuffle(rows)
        fit = rows[:int(0.8 * len(rows))]  # same 80% fit split as textclf.train_and_evaluate
        model = {"agency_of": agency_of, "clf": textclf.build_model().fit([r["text"] for r in fit],
                                                                        [r["complaint_type"] for r in fit])}
        h, w = textclf.evaluate(model, hand), textclf.evaluate(model, llm_rows)
        out[name] = {"train_rows": len(fit), **{f"handwritten_{k}": h[k] for k in (
            "type_macro_f1", "type_accuracy", "type_top3_accuracy", "agency_accuracy", "ece_top1")},
            "llm_set_type_accuracy": w["type_accuracy"], "llm_set_agency_accuracy": w["agency_accuracy"]}
        print(name, out[name], file=sys.stderr)
    _write("textclf_ablation", {"variants": out, "note": "Pick a variant on a validation split, not on the "
                                "handwritten test set; this table is for reading, the saved model is unchanged."})


def rag_split() -> None:
    rows = [json.loads(line) for line in rag.HELDOUT.read_text(encoding="utf-8").splitlines() if line.strip()]
    index, out = rag.load_index(), {}
    with tempfile.TemporaryDirectory() as d:
        tmp = Path(d) / "rag_part.jsonl"
        for name, part in (("original_128", rows[:128]), ("added", rows[128:])):
            tmp.write_text("".join(json.dumps(r) + "\n" for r in part), encoding="utf-8")
            out[name] = rag.evaluate(index, tmp, ("extractive",))
            out[name]["set"] = name
    _write("rag_heldout_split", out)


def duration_by_agency(top: int = 8) -> None:
    """Saved duration model vs the segment-median baseline per agency on the 2025 test window, plus an
    NYPD-only refit: decides whether NYPD needs its own model segment (plan §3.5, Phase 4)."""
    import numpy as np

    from cityops import duration

    model = _model_file(duration.MODEL_VERSION)
    test = tuple(map(date.fromisoformat, config.SPLITS["test"]))
    with duckdb.connect(str(config.DB_PATH), read_only=True) as con:
        df = duration.load(con, *test, model["train"], 1_000_000)
        nypd_train = duration.load(con, *model["train"], model["train"], 1_000_000)
    nypd_train = nypd_train[nypd_train.agency == "NYPD"]
    nypd_model = duration.train(nypd_train)
    rows = df[df.y_log_duration.notna()]
    err_model = np.abs(rows.y_log_duration - model["reg"].predict(rows[duration.FEATURES]))
    err_base = np.abs(rows.y_log_duration - rows.seg_median)
    out = {}
    for agency in rows.agency.value_counts().index[:top]:
        m = (rows.agency == agency).to_numpy()
        out[agency] = {"n": int(m.sum()), "model_mae_log1p": round(float(err_model[m].mean()), 4),
                       "baseline_mae_log1p": round(float(err_base[m].mean()), 4)}
    m = (rows.agency == "NYPD").to_numpy()
    split = np.abs(rows.y_log_duration[m] - nypd_model["reg"].predict(rows[m][duration.FEATURES]))
    out["NYPD"]["nypd_only_model_mae_log1p"] = round(float(split.mean()), 4)
    _write("duration_by_agency", {"model": model["version"], "test": config.SPLITS["test"], "agencies": out,
                                  "note": "MAE on log(1 + hours); lower is better. nypd_only_model is trained on "
                                          "NYPD rows of the same train window."})


def _model_file(version: str) -> dict:
    return joblib.load(config.MODELS_DIR / f"{version}.joblib")


def main() -> None:
    p = argparse.ArgumentParser()
    p.add_argument("cmd", choices=["assistant", "textclf", "ablation", "rag-split", "duration-agency"])
    p.add_argument("--mode", choices=["keyword", "gemini"], default="keyword")
    a = p.parse_args()
    {"assistant": lambda: assistant_split(a.mode), "textclf": textclf_sets, "ablation": ablation,
     "rag-split": rag_split, "duration-agency": duration_by_agency}[a.cmd]()


if __name__ == "__main__":
    main()
