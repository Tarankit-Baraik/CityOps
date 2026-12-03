import json
import os

from cityops import config


def test_dotenv_strips_quotes_and_env_wins(tmp_path, monkeypatch):
    env = tmp_path / ".env"
    env.write_text('A_KEY="quoted value"\nB_KEY=\'single\'\n# C_KEY=comment\nD_KEY=from-file\n', encoding="utf-8")
    for k in ("A_KEY", "B_KEY", "C_KEY"):
        monkeypatch.delenv(k, raising=False)
    monkeypatch.setenv("D_KEY", "from-env")
    config._load_dotenv(env)
    assert os.environ["A_KEY"] == "quoted value" and os.environ["B_KEY"] == "single"
    assert "C_KEY" not in os.environ and os.environ["D_KEY"] == "from-env"
    for k in ("A_KEY", "B_KEY"):
        monkeypatch.delenv(k)


def test_read_reports_uses_the_one_list(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "REPORTS_DIR", tmp_path)
    (tmp_path / "rag_eval.json").write_text(json.dumps({"hit@5": 0.75}), encoding="utf-8")
    (tmp_path / "not_listed.json").write_text("{}", encoding="utf-8")
    assert config.read_reports() == {"rag_eval": {"hit@5": 0.75}}
