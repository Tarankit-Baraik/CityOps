"""Complaint text -> problem type (-> agency via the routing baseline).

NYC 311 has no citizen-written text, so training text is synthetic:
  template generator (deterministic, no LLM; also the non-LLM mode) and Gemini generator (free tier, cached).
The only trusted test set is evals/handwritten_complaints.csv, written by a person (see evals/README.md).
Usage:
  python -m cityops.textclf classes
  python -m cityops.textclf generate --source template --per-class 200
  python -m cityops.textclf generate --source gemini --per-class 100
  python -m cityops.textclf train --sources template,gemini
"""

import argparse
import csv
import json
import random
from datetime import UTC, datetime
from pathlib import Path

import duckdb
import joblib
import numpy as np
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import LogisticRegression
from sklearn.pipeline import FeatureUnion, make_pipeline

from cityops import config, llm
from cityops.baselines import prf
from cityops.duration import ece

MODEL_VERSION = "textclf-tfidf-lr-v1"
SYNTH_DIR = config.DATA_DIR / "synthetic"
HANDWRITTEN = Path("evals/handwritten_complaints.csv")
N_CLASSES = 40
TEXT_CONFIDENCE = 0.5  # top probability below this -> needs human triage
FIELDS = ["text", "complaint_type", "descriptor", "location_type", "style", "source"]


def build_classes(con, train: tuple[str, str] = config.SPLITS["train"], n: int = N_CLASSES) -> list[dict]:
    """Top problem types in the train window with their majority agency, common details and locations."""
    rows = con.execute("""
        WITH t AS (SELECT * FROM silver_requests
                   WHERE created_local >= CAST($s AS DATE) AND created_local < CAST($e AS DATE)
                     AND agency IS NOT NULL AND complaint_type IS NOT NULL),
        top AS (SELECT complaint_type, count(*) AS n FROM t GROUP BY 1 ORDER BY n DESC LIMIT $n)
        SELECT top.complaint_type, top.n,
               (SELECT agency FROM t WHERE t.complaint_type = top.complaint_type
                GROUP BY agency ORDER BY count(*) DESC, agency LIMIT 1) AS agency,
               (SELECT list(descriptor ORDER BY c DESC)[:6] FROM (SELECT descriptor, count(*) c FROM t
                WHERE t.complaint_type = top.complaint_type AND descriptor IS NOT NULL GROUP BY 1)) AS descriptors,
               (SELECT list(location_type ORDER BY c DESC)[:4] FROM (SELECT location_type, count(*) c FROM t
                WHERE t.complaint_type = top.complaint_type AND location_type IS NOT NULL GROUP BY 1)) AS locations
        FROM top ORDER BY top.n DESC""", {"s": train[0], "e": train[1], "n": n}).fetchall()
    return [{"complaint_type": c, "n": k, "agency": a, "descriptors": d or [c], "locations": loc or ["street"]}
            for c, k, a, d, loc in rows]


TEMPLATES = {
    "terse": ["{d} - {loc}", "{d} at {loc} again", "{t_l}, {d_l}, {loc}"],
    "polite": ["Hello, I would like to report {d_l} at the {loc}. Thank you.",
               "Could someone please check {d_l} by the {loc}? It has been there a few days."],
    "angry": ["This is the third time I report {d_l} at the {loc}. FIX IT!!",
              "Fed up with {d_l} near my {loc}, nobody ever does anything about it"],
    "vague": ["problem with {d_l} again", "something wrong with {t_l} outside, please send someone"],
}


def _typos(text: str, rng: random.Random, n: int = 2) -> str:
    chars = list(text)
    for _ in range(n):
        i = rng.randrange(1, max(2, len(chars) - 1))
        if rng.random() < 0.5 and i < len(chars) - 1:
            chars[i], chars[i + 1] = chars[i + 1], chars[i]
        elif len(chars) > 3:
            del chars[i]
    return "".join(chars)


def generate_templates(classes: list[dict], per_class: int, seed: int = 42) -> list[dict]:
    rng = random.Random(seed)
    out = []
    for c in classes:
        for i in range(per_class):
            d, loc = rng.choice(c["descriptors"]), rng.choice(c["locations"]).lower()
            style = rng.choice([*TEMPLATES, "misspelled"])
            template = rng.choice(TEMPLATES["polite" if style == "misspelled" else style])
            text = template.format(d=d, d_l=d.lower(), t_l=c["complaint_type"].lower(), loc=loc)
            if style == "misspelled":
                text = _typos(text, rng)
            out.append({"text": text, "complaint_type": c["complaint_type"], "descriptor": d,
                        "location_type": loc, "style": style, "source": "template"})
    return out


GEMINI_PROMPT = """Write {n} different short complaints (one or two sentences each) that a New York City resident \
might send to the city's non-emergency service line.
Every complaint must be about this problem: "{t}", detail "{d}", at location type "{loc}".
Vary the style: some terse, some angry, some with spelling mistakes, some vague, some polite.
Do not name any city agency, do not write "311", and do not include names, phone numbers or exact addresses.
Return a JSON array of {n} strings."""


def generate_gemini(classes: list[dict], per_class: int, batch: int = 10) -> list[dict]:
    # shortcut: no client-side RPM pacing; relies on 429 backoff in llm.py. Add pacing if free-tier quota bites.
    schema = {"type": "array", "items": {"type": "string"}}
    out = []
    for c in classes:
        for b in range(max(1, per_class // batch)):
            d = c["descriptors"][b % len(c["descriptors"])]
            loc = c["locations"][b % len(c["locations"])].lower()
            texts = llm.generate_json(GEMINI_PROMPT.format(n=batch, t=c["complaint_type"], d=d, loc=loc), schema)
            if not isinstance(texts, list):
                raise llm.LLMError(f"expected a JSON array, got {type(texts).__name__}")
            for text in {t.strip() for t in texts if isinstance(t, str) and 5 <= len(t.strip()) <= 400}:
                out.append({"text": text, "complaint_type": c["complaint_type"], "descriptor": d,
                            "location_type": loc, "style": "mixed", "source": "gemini"})
    return out


def read_csv(path: Path) -> list[dict]:
    if not path.exists():
        return []
    with path.open(encoding="utf-8", newline="") as f:
        reader = csv.DictReader(f)
        if not {"text", "complaint_type"} <= set(reader.fieldnames or []):  # a lost header silently eats every row
            raise ValueError(f"{path}: first line must be the header text,complaint_type,... (got {reader.fieldnames})")
        return [r for r in reader if r.get("text", "").strip()]


def write_csv(path: Path, rows: list[dict]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=FIELDS)
        w.writeheader()
        w.writerows(rows)


def build_model():
    features = FeatureUnion([
        ("word", TfidfVectorizer(ngram_range=(1, 2), min_df=2, sublinear_tf=True)),
        ("char", TfidfVectorizer(analyzer="char_wb", ngram_range=(3, 5), min_df=2, sublinear_tf=True)),
    ])
    return make_pipeline(features, LogisticRegression(max_iter=2000, C=5.0))


def predict(model: dict, texts: list[str], k: int = 3) -> list[dict]:
    proba = model["clf"].predict_proba(texts)
    labels = model["clf"].classes_
    out = []
    for p in proba:
        top = np.argsort(p)[::-1][:k]
        recs = [{"complaint_type": labels[i], "probability": round(float(p[i]), 4),
                 "agency": model["agency_of"].get(labels[i])} for i in top]
        out.append({"recommendations": recs, "needs_human_triage": recs[0]["probability"] < TEXT_CONFIDENCE})
    return out


def evaluate(model: dict, rows: list[dict]) -> dict:
    known = [r for r in rows if r["complaint_type"] in model["agency_of"]]
    if not known:
        return {"n": 0, "out_of_scope": len(rows)}
    preds = predict(model, [r["text"] for r in known])
    top1 = [p["recommendations"][0] for p in preds]
    conf_types, conf_agency = {}, {}
    for r, t in zip(known, top1):
        conf_types[(r["complaint_type"], t["complaint_type"])] = conf_types.get(
            (r["complaint_type"], t["complaint_type"]), 0) + 1
        pair = (model["agency_of"][r["complaint_type"]], t["agency"])
        conf_agency[pair] = conf_agency.get(pair, 0) + 1
    correct = np.array([r["complaint_type"] == t["complaint_type"] for r, t in zip(known, top1)])
    conf = np.array([t["probability"] for t in top1])
    accepted = conf >= TEXT_CONFIDENCE
    types = prf(conf_types)
    return {
        "n": len(known), "out_of_scope": len(rows) - len(known),
        "type_macro_f1": types["macro_f1"], "type_accuracy": types["accuracy"],
        "type_top3_accuracy": round(float(np.mean([r["complaint_type"] in {x["complaint_type"] for x in p[
            "recommendations"]} for r, p in zip(known, preds)])), 4),
        "agency_accuracy": prf(conf_agency)["accuracy"],
        "agency_confusions": [{"true": a, "pred": b, "n": n} for (a, b), n in
                              sorted(conf_agency.items(), key=lambda kv: -kv[1]) if a != b][:10],
        "ece_top1": round(ece(correct.astype(int), conf), 4),
        "coverage_at_threshold": round(float(accepted.mean()), 4),
        "accuracy_when_accepted": round(float(correct[accepted].mean()), 4) if accepted.any() else None,
    }


def train_and_evaluate(sources: list[str], seed: int = 42) -> tuple[dict, dict]:
    classes = json.loads((SYNTH_DIR / "classes.json").read_text())
    agency_of = {c["complaint_type"]: c["agency"] for c in classes}
    by_source = {s: read_csv(SYNTH_DIR / f"{s}.csv") for s in ("template", "gemini")}
    train_rows = [r for s in sources for r in by_source[s]]
    if not train_rows:
        raise SystemExit(f"no synthetic rows for {sources}; run `generate` first")
    rng = random.Random(seed)
    rng.shuffle(train_rows)
    cut = int(0.8 * len(train_rows))
    fit_rows, inflated_rows = train_rows[:cut], train_rows[cut:]
    model = {"version": MODEL_VERSION, "sources": sources, "agency_of": agency_of,
             "trained_at": datetime.now(UTC).isoformat(timespec="seconds")}
    model["clf"] = build_model().fit([r["text"] for r in fit_rows], [r["complaint_type"] for r in fit_rows])
    handwritten = read_csv(HANDWRITTEN)
    report = {
        "model": MODEL_VERSION, "train_sources": sources, "train_rows": len(fit_rows), "classes": len(classes),
        "confidence_threshold": TEXT_CONFIDENCE,
        "handwritten_trusted": evaluate(model, handwritten) if handwritten else
        {"n": 0, "note": f"no rows yet in {HANDWRITTEN}; see evals/README.md"},
        "same_source_holdout_inflated": evaluate(model, inflated_rows),
    }
    for s, rows in by_source.items():
        if s not in sources and rows:
            report[f"cross_generator_{s}"] = evaluate(model, rows)
    return model, report


def main(argv: list[str] | None = None) -> None:
    p = argparse.ArgumentParser(prog="cityops.textclf")
    sub = p.add_subparsers(dest="cmd", required=True)
    sub.add_parser("classes", help="derive the class list from silver (train window)")
    g = sub.add_parser("generate")
    g.add_argument("--source", choices=["template", "gemini"], required=True)
    g.add_argument("--per-class", type=int, default=200)
    t = sub.add_parser("train")
    t.add_argument("--sources", default="template", help="comma-separated: template,gemini")
    args = p.parse_args(argv)

    if args.cmd == "classes":
        with duckdb.connect(str(config.DB_PATH), read_only=True) as con:
            classes = build_classes(con)
        SYNTH_DIR.mkdir(parents=True, exist_ok=True)
        (SYNTH_DIR / "classes.json").write_text(json.dumps(classes, indent=2))
        print(f"{len(classes)} classes -> {SYNTH_DIR / 'classes.json'}")
    elif args.cmd == "generate":
        classes = json.loads((SYNTH_DIR / "classes.json").read_text())
        gen = generate_templates if args.source == "template" else generate_gemini
        rows = gen(classes, args.per_class)
        write_csv(SYNTH_DIR / f"{args.source}.csv", rows)
        print(f"{len(rows)} {args.source} rows -> {SYNTH_DIR / (args.source + '.csv')}")
    else:
        model, report = train_and_evaluate(args.sources.split(","))
        config.MODELS_DIR.mkdir(parents=True, exist_ok=True)
        joblib.dump(model, config.MODELS_DIR / f"{MODEL_VERSION}.joblib")
        config.REPORTS_DIR.mkdir(parents=True, exist_ok=True)
        (config.REPORTS_DIR / "textclf_eval.json").write_text(json.dumps(report, indent=2))
        print(json.dumps({k: v for k, v in report.items() if isinstance(v, dict)}, indent=2))


if __name__ == "__main__":
    main()
