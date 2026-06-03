from __future__ import annotations

from audio_alfred.cli import main


def test_doctor_runs(capsys):
    rc = main(["doctor"])
    out = capsys.readouterr().out
    assert "environment self-check" in out
    assert rc in (0, 1)


def test_compare_then_predict(tiny_dataset, held_out, tmp_path, capsys):
    liked, disliked = tiny_dataset
    model_path = tmp_path / "best.joblib"
    report_csv = tmp_path / "bench.csv"
    rc = main([
        "compare", "--liked", str(liked), "--disliked", str(disliked),
        "--backends", "handcrafted,dummy", "--models", "logreg",
        "--test-size", "0.0", "--no-cache",
        "--out-model", str(model_path), "--out-report", str(report_csv),
    ])
    assert rc == 0
    assert model_path.exists() and report_csv.exists()
    assert "Leaderboard" in capsys.readouterr().out

    tone_path, _ = held_out
    rc = main(["predict", "--model", str(model_path), "--target", str(tone_path), "--no-cache"])
    assert rc == 0
    assert "liked_prob" in capsys.readouterr().out


def test_train_cli(tiny_dataset, tmp_path, capsys):
    liked, disliked = tiny_dataset
    out = tmp_path / "m.joblib"
    rc = main([
        "train", "--liked", str(liked), "--disliked", str(disliked),
        "--features", "handcrafted", "--model", "logreg", "--no-cache",
        "--out", str(out),
    ])
    assert rc == 0
    assert out.exists()
    assert "Saved model" in capsys.readouterr().out
