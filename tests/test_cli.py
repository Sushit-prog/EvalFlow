"""Tests for the CLI: run (no-post), init, report, config env overrides."""

from __future__ import annotations

from pathlib import Path

from typer.testing import CliRunner

from cli.config import load_config
from cli.main import app
from cli.runner import FakeRunner

runner = CliRunner()


def test_init_scaffolds_project(tmp_path):
    r = runner.invoke(app, ["init", "--target", str(tmp_path)])
    assert r.exit_code == 0
    assert (tmp_path / "evalflow.yml").exists()
    assert (tmp_path / ".github" / "workflows" / "evalflow.yml").exists()
    assert (tmp_path / "evals" / "test_sample.py").exists()


def test_init_idempotent(tmp_path):
    runner.invoke(app, ["init", "--target", str(tmp_path)])
    r = runner.invoke(app, ["init", "--target", str(tmp_path)])
    assert r.exit_code == 0
    assert "Nothing to do" in r.stdout


def test_config_defaults_and_overrides(tmp_path):
    cfg_path = tmp_path / "evalflow.yml"
    cfg_path.write_text(
        "suite:\n  id: my-suite\n  test_dir: evals\n"
        "regression:\n  pass_rate_drop_pp: 5.0\n",
        encoding="utf-8",
    )
    cfg = load_config(cfg_path)
    assert cfg.suite.id == "my-suite"
    assert cfg.regression.pass_rate_drop_pp == 5.0
    assert cfg.regression.latency_increase_pct == 20.0  # default preserved
    assert cfg.quarantine.window == 5
    t = cfg.thresholds()
    assert t.pass_rate_drop_pp == 5.0


def test_run_no_post_render_summary(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    (tmp_path / "evalflow.yml").write_text(
        "suite:\n  id: demo\n  test_dir: evals\n", encoding="utf-8"
    )
    evals = tmp_path / "evals"
    evals.mkdir()
    (evals / "test_demo.py").write_text(
        "def test_ok():\n    assert True\n", encoding="utf-8"
    )
    r = runner.invoke(
        app,
        ["run", "--config", "evalflow.yml", "--no-post"],
        catch_exceptions=False,
    )
    assert r.exit_code == 0
    assert "Pass rate" in r.stdout
    assert "100.0%" in r.stdout


def test_report_renders_saved_comment(tmp_path):
    v = {"verdict": "pass", "comment": "**EvalFlow: no regression**"}
    f = tmp_path / "verdict.json"
    import json

    f.write_text(json.dumps(v), encoding="utf-8")
    r = runner.invoke(app, ["report", str(f)])
    assert r.exit_code == 0
    assert "no regression" in r.stdout


def test_fake_runner_deterministic():
    f = FakeRunner([("a", True), ("b", False)])
    cases, wall = f.run()
    assert [c["passed"] for c in cases] == [True, False]
    assert wall == 1500


def test_run_block_on_regression_exit_code(tmp_path, monkeypatch):
    """A `regression` verdict + --block-on-regression => CLI exits 1."""
    from cli import main as cli_main
    from cli.runner import FakeRunner

    cfg = tmp_path / "evalflow.yml"
    cfg.write_text(
        "suite:\n  id: demo\n  test_dir: evals\nservice:\n  url: http://svc:8000\n",
        encoding="utf-8",
    )
    monkeypatch.chdir(tmp_path)

    class FakeClient:
        def __init__(self, config):
            pass

        def ping(self):
            return True

        def ingest_run(self, **kwargs):
            return 1

        def evaluate(self, run_id, thresholds):
            return {
                "verdict": "regression",
                "comment": "**regression detected**",
                "flags": [],
                "quarantined": [],
            }

    monkeypatch.setattr(cli_main, "EvalFlowClient", FakeClient)
    monkeypatch.setattr(
        cli_main, "PytestRunner", lambda **kw: FakeRunner([("a", True), ("b", False)])
    )

    r = runner.invoke(
        app,
        ["run", "--config", "evalflow.yml", "--block-on-regression"],
        catch_exceptions=False,
    )
    assert r.exit_code == 1

    r2 = runner.invoke(app, ["run", "--config", "evalflow.yml"])
    assert r2.exit_code == 0


def test_run_error_when_service_down(tmp_path, monkeypatch):
    from cli import main as cli_main
    from cli.runner import FakeRunner

    cfg = tmp_path / "evalflow.yml"
    cfg.write_text(
        "suite:\n  id: demo\n  test_dir: evals\nservice:\n  url: http://down:8000\n",
        encoding="utf-8",
    )
    monkeypatch.chdir(tmp_path)

    class DownClient:
        def __init__(self, config):
            pass

        def ping(self):
            return False

    monkeypatch.setattr(cli_main, "EvalFlowClient", DownClient)
    monkeypatch.setattr(
        cli_main, "PytestRunner", lambda **kw: FakeRunner([("a", True)])
    )

    # With comment/json requested, service-down is a hard error (exit 2).
    r = runner.invoke(
        app,
        ["run", "--config", "evalflow.yml", "--comment-out", "c.md"],
        catch_exceptions=False,
    )
    assert r.exit_code == 2

    # Without them, it degrades to a local summary (exit 0).
    r2 = runner.invoke(app, ["run", "--config", "evalflow.yml"], catch_exceptions=False)
    assert r2.exit_code == 0
