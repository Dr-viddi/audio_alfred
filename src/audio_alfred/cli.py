from __future__ import annotations

import argparse
import tempfile
from pathlib import Path

import numpy as np

from . import __version__
from .config import Config


def _make_config(args) -> Config:
    seg = getattr(args, "segment_seconds", 30.0)
    seg = None if (seg is None or seg <= 0) else float(seg)
    return Config(sample_rate=getattr(args, "sample_rate", 22050), segment_seconds=seg)


def _split_csv(value):
    if value is None:
        return None
    return [s.strip() for s in value.split(",") if s.strip()]


def _tone(freq, sr=22050, dur=1.0):
    t = np.linspace(0, dur, int(sr * dur), endpoint=False)
    return (0.3 * np.sin(2 * np.pi * freq * t)).astype(np.float32)


def cmd_doctor(args) -> int:
    import soundfile as sf

    from .audio_io import load_audio, mp3_support
    from .features import DEFAULT_BACKENDS, available_backends

    print(f"audio_alfred {__version__} — environment self-check\n")
    ok = True

    try:
        with tempfile.TemporaryDirectory() as d:
            wav = Path(d) / "tone.wav"
            sf.write(wav, _tone(440), 22050)
            y, _ = load_audio(wav, sr=22050, segment_seconds=None)
        print(f"  [PASS] WAV decode (round-trip {y.size} samples)")
    except Exception as exc:
        ok = False
        print(f"  [FAIL] WAV decode: {exc}")

    mpeg_ok, reason = mp3_support()
    if mpeg_ok:
        try:
            with tempfile.TemporaryDirectory() as d:
                mp3 = Path(d) / "tone.mp3"
                sf.write(mp3, _tone(440), 22050, format="MP3")
                y, _ = load_audio(mp3, sr=22050, segment_seconds=None)
            print(f"  [PASS] MP3 decode ({reason}; round-trip {y.size} samples)")
        except Exception as exc:
            ok = False
            print(f"  [FAIL] MP3 round-trip despite advertised support: {exc}")
    else:
        ok = False
        print(f"  [FAIL] MP3 decode: {reason}")

    print("\n  Feature backends:")
    for name, avail, why in available_backends(DEFAULT_BACKENDS):
        print(f"    - {name:12s}: {'available' if avail else 'NOT installed — ' + why}")

    print("\n" + ("OK — environment ready." if ok else "Some checks FAILED (see above)."))
    return 0 if ok else 1


def cmd_extract(args) -> int:
    from tqdm import tqdm

    from .dataset import _safe_featurize, scan_folder
    from .features import get_backend

    cfg = _make_config(args)
    backend = get_backend(args.backend)
    avail, reason = backend.available()
    if not avail:
        print(f"backend '{args.backend}' unavailable: {reason}")
        return 1
    target = Path(args.target)
    paths = scan_folder(target) if target.is_dir() else [target]
    if not paths:
        print(f"No audio files found at {target}")
        return 1
    n_ok = n_skip = 0
    for p in tqdm(paths, desc=f"[{backend.name}] extract"):
        _p, vec, _names, err = _safe_featurize(p, backend, cfg, not args.no_cache)
        n_skip, n_ok = (n_skip + 1, n_ok) if err else (n_skip, n_ok + 1)
    print(f"Extracted {n_ok} files ({n_skip} skipped) with backend '{backend.name}'.")
    return 0


def cmd_compare(args) -> int:
    from .benchmark import format_leaderboard, run_benchmark
    from .persistence import save_bundle

    cfg = _make_config(args)
    report = run_benchmark(
        args.liked, args.disliked, cfg,
        backends=_split_csv(args.backends), models=_split_csv(args.models),
        cv_splits=args.cv, test_size=args.test_size, use_cache=not args.no_cache,
    )
    print("\n=== Leaderboard (sorted by best available ROC-AUC) ===")
    print(format_leaderboard(report.table))
    if args.out_report:
        report.table.to_csv(args.out_report, index=False)
        print(f"\nWrote leaderboard CSV -> {args.out_report}")
    best = report.best_row
    print(f"\nBest: backend='{best['backend']}' model='{best['model']}'")
    if args.out_model and report.best_bundle is not None:
        save_bundle(report.best_bundle, args.out_model)
        print(f"Saved best model -> {args.out_model}")
    return 0


def cmd_train(args) -> int:
    from .benchmark import train_one
    from .persistence import save_bundle

    cfg = _make_config(args)
    bundle, cv = train_one(
        args.liked, args.disliked, cfg,
        backend_name=args.features, model_name=args.model,
        cv_splits=args.cv, use_cache=not args.no_cache,
    )
    print(
        f"\nCV (backend='{args.features}', model='{args.model}'): "
        f"ROC-AUC={cv['roc_auc']:.3f} acc={cv['accuracy']:.3f} "
        f"bal_acc={cv['balanced_accuracy']:.3f} f1={cv['f1']:.3f} (splits={cv['cv_splits']})"
    )
    save_bundle(bundle, args.out)
    print(f"Saved model -> {args.out}")
    return 0


def cmd_predict(args) -> int:
    import pandas as pd

    from .persistence import load_bundle
    from .predict import predict_target, predictions_to_frame

    bundle = load_bundle(args.model)
    lp = bundle.load_params
    cfg = Config(
        sample_rate=lp.get("sample_rate", 22050),
        segment_seconds=lp.get("segment_seconds", 30.0),
        offset_mode=lp.get("offset_mode", "center"),
        n_fft=lp.get("n_fft", 2048),
        hop_length=lp.get("hop_length", 512),
        n_mfcc=lp.get("n_mfcc", 20),
    )
    preds = predict_target(args.target, bundle, cfg, threshold=args.threshold,
                           use_cache=not args.no_cache)
    if not preds:
        print(f"No audio files found at {args.target}")
        return 1
    df = predictions_to_frame(preds)
    with pd.option_context("display.max_rows", None, "display.width", 200):
        print(df.to_string(index=False))
    if args.out:
        df.to_csv(args.out, index=False)
        print(f"\nWrote predictions -> {args.out}")
    n_err = int((df["label"] == "ERROR").sum())
    if n_err:
        print(f"({n_err} file(s) could not be decoded.)")
    return 0


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        prog="audio_alfred",
        description="Learn your music taste from liked/disliked MP3s and benchmark approaches.",
    )
    p.add_argument("--version", action="version", version=f"audio_alfred {__version__}")
    sub = p.add_subparsers(dest="command", required=True)

    def add_common(sp):
        sp.add_argument("--sample-rate", type=int, default=22050)
        sp.add_argument("--segment-seconds", type=float, default=30.0,
                        help="Analyze a central N-second segment (0 = whole track).")
        sp.add_argument("--no-cache", action="store_true", help="Bypass the feature cache.")

    sp = sub.add_parser("doctor", help="Verify audio decoding and list backends.")
    sp.set_defaults(func=cmd_doctor)

    sp = sub.add_parser("extract", help="Extract and cache features for a file/folder.")
    sp.add_argument("--backend", default="handcrafted")
    sp.add_argument("--target", required=True)
    add_common(sp)
    sp.set_defaults(func=cmd_extract)

    sp = sub.add_parser("compare", help="Benchmark backends x models and save the best.")
    sp.add_argument("--liked", required=True)
    sp.add_argument("--disliked", required=True)
    sp.add_argument("--backends", default="auto",
                    help="csv of backends or 'auto' (handcrafted,panns,openl3,mert,combined).")
    sp.add_argument("--models", default=None, help="csv of models (default: all).")
    sp.add_argument("--cv", type=int, default=5)
    sp.add_argument("--test-size", type=float, default=0.2)
    sp.add_argument("--out-report", default=None)
    sp.add_argument("--out-model", default=None)
    add_common(sp)
    sp.set_defaults(func=cmd_compare)

    sp = sub.add_parser("train", help="Train one backend+model and save it.")
    sp.add_argument("--liked", required=True)
    sp.add_argument("--disliked", required=True)
    sp.add_argument("--features", default="handcrafted",
                    help="handcrafted | panns | openl3 | mert | combined")
    sp.add_argument("--model", default="logreg",
                    help="logreg | svc | random_forest | gradient_boosting")
    sp.add_argument("--cv", type=int, default=5)
    sp.add_argument("--out", default="models/taste_model.joblib")
    add_common(sp)
    sp.set_defaults(func=cmd_train)

    sp = sub.add_parser("predict", help="Score a file/folder with a saved model.")
    sp.add_argument("--model", required=True)
    sp.add_argument("--target", required=True)
    sp.add_argument("--threshold", type=float, default=0.5)
    sp.add_argument("--out", default=None)
    add_common(sp)
    sp.set_defaults(func=cmd_predict)

    return p


def main(argv=None) -> int:
    args = build_parser().parse_args(argv)
    return args.func(args)
