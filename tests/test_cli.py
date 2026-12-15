"""CLI smoke tests via Typer CliRunner."""

from __future__ import annotations

from pathlib import Path

from typer.testing import CliRunner

from dlis_to_parquet.cli import app

runner = CliRunner()


def test_cli_generate_inspect_convert_validate_query(tmp_path: Path) -> None:
    sample = tmp_path / "sample.dlis"
    r_gen = runner.invoke(app, ["generate-sample", str(sample)])
    assert r_gen.exit_code == 0
    assert sample.exists()

    r_insp = runner.invoke(app, ["inspect", str(sample)])
    assert r_insp.exit_code == 0
    assert "NORTHSEA-EXPL-01" in r_insp.stdout

    lh = tmp_path / "lh"
    r_conv = runner.invoke(app, ["convert", str(sample), str(lh)])
    assert r_conv.exit_code == 0

    r_val = runner.invoke(app, ["validate", str(lh / "silver")])
    assert r_val.exit_code == 0
    assert "READY" in r_val.stdout

    r_q = runner.invoke(
        app,
        ["query", str(lh), "SELECT COUNT(*) AS n FROM gold_logs"],
    )
    assert r_q.exit_code == 0
    assert "2000" in r_q.stdout
