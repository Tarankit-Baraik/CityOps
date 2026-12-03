import json

import duckdb
import pytest
from fastapi.testclient import TestClient

from cityops import config, llm, textclf

CLASSES = [
    {"complaint_type": "Noise - Residential", "agency": "NYPD", "descriptors": ["Loud Music/Party", "Banging/Pounding"],
     "locations": ["Residential Building/House"]},
    {"complaint_type": "Noise", "agency": "DEP", "descriptors": ["Noise: Construction Before/After Hours",
                                                                 "Noise: Air Condition/Ventilation Equipment"],
     "locations": ["Street"]},
    {"complaint_type": "Street Condition", "agency": "DOT", "descriptors": ["Pothole", "Cave-in"],
     "locations": ["Street"]},
]


def test_templates_are_deterministic_and_cover_classes():
    a = textclf.generate_templates(CLASSES, 30)
    assert a == textclf.generate_templates(CLASSES, 30)
    assert {r["complaint_type"] for r in a} == {c["complaint_type"] for c in CLASSES}
    assert {r["style"] for r in a} >= {"terse", "misspelled"}


def test_build_classes_from_silver(silver_db):
    with duckdb.connect(str(silver_db[0]), read_only=True) as con:
        classes = textclf.build_classes(con, ("2022-01-01", "2023-01-01"), n=2)
    assert classes[0]["complaint_type"] == "Illegal Parking" and classes[0]["agency"] == "NYPD"


def test_gemini_generator_validates_output(monkeypatch):
    monkeypatch.setattr(llm, "generate_json", lambda prompt, schema: ["my neighbor plays music all night", 7, "x"])
    rows = textclf.generate_gemini(CLASSES[:1], per_class=10)
    assert [r["text"] for r in rows] == ["my neighbor plays music all night"]  # non-strings and too-short dropped


def test_train_evaluate_predict_and_api(tmp_path, monkeypatch):
    monkeypatch.setattr(textclf, "SYNTH_DIR", tmp_path)
    monkeypatch.setattr(textclf, "HANDWRITTEN", tmp_path / "hand.csv")
    monkeypatch.setattr(config, "MODELS_DIR", tmp_path / "models")
    (tmp_path / "classes.json").write_text(json.dumps(CLASSES))
    textclf.write_csv(tmp_path / "template.csv", textclf.generate_templates(CLASSES, 60))
    (tmp_path / "hand.csv").write_text("text,complaint_type,notes\n"
                                       "huge pothole on my street,Street Condition,\n"
                                       "party upstairs every night,Noise - Residential,\n"
                                       "my cat is lost,Lost Pet,\n", encoding="utf-8")
    model, report = textclf.train_and_evaluate(["template"])
    hand = report["handwritten_trusted"]
    assert hand["n"] == 2 and hand["out_of_scope"] == 1
    assert report["same_source_holdout_inflated"]["type_accuracy"] > 0.8

    import joblib
    (tmp_path / "models").mkdir()
    joblib.dump(model, tmp_path / "models" / f"{textclf.MODEL_VERSION}.joblib")
    from cityops.api import app

    r = TestClient(app).post("/api/v1/requests/classify", json={"text": "pothole cave-in on the street"}).json()
    assert r["recommendations"][0]["complaint_type"] == "Street Condition"
    assert r["recommendations"][0]["agency"] == "DOT"
    assert TestClient(app).post("/api/v1/requests/classify", json={"text": ""}).status_code == 422


def test_read_csv_refuses_a_file_without_its_header(tmp_path):
    good, bad = tmp_path / "good.csv", tmp_path / "bad.csv"
    good.write_text('text,complaint_type,notes\n"rats in my basement","Rodent",""\n\n', encoding="utf-8")
    bad.write_text('"rats in my basement","Rodent",""\n"no heat","HEAT/HOT WATER",""\n', encoding="utf-8")
    assert [r["complaint_type"] for r in textclf.read_csv(good)] == ["Rodent"]
    with pytest.raises(ValueError, match="header"):
        textclf.read_csv(bad)  # used to return [] and report "no rows yet"
