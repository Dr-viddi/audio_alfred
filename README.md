# audio_alfred

Learn your **music taste** from local MP3s and **benchmark** different audio-classification
approaches against each other.

You provide two folders — `liked/` and `disliked/` — and `audio_alfred`:

1. Turns every track into features using one or more **backends**:
   - `handcrafted` — classic librosa descriptors (MFCCs, chroma, spectral, tempo, …), CPU-only, no downloads.
   - `panns` — PANNs CNN14 deep embeddings (PyTorch).
   - `openl3` — OpenL3 music embeddings (TensorFlow).
   - `mert` — MERT music-understanding transformer (HuggingFace).
   - `combined` — all available backends concatenated.
2. Trains several **classifiers** (logistic regression, SVM, random forest, gradient boosting)
   on each backend and reports a **leaderboard** (cross-validated ROC-AUC, accuracy, …).
3. Saves the winning model so you can **score new songs** by predicted "liked" probability.

## Requirements

- Python 3.10+ (developed on 3.11), CPU is enough. A GPU, if present, speeds up the deep backends.
- **No system `ffmpeg`/`libsndfile` needed** — the `soundfile` wheel bundles a libsndfile that
  decodes MP3 directly.

## Setup

```bash
# Core (handcrafted features) + dev tools:
bash setup.sh
# …or manually:
pip install -e ".[dev]"

# To compare the deep-embedding backends too, install the extras you want:
pip install -e ".[all]"          # panns + openl3 + mert
pip install -e ".[panns]"        # just one, etc.

# Verify the environment can decode audio and see which backends are installed:
python -m audio_alfred doctor
```

The deep backends download their model weights on first use (needs network).
Each backend is optional: if its dependencies aren't installed it is simply skipped.

## Prepare your data

Drop MP3s (or wav/flac/ogg/m4a) into:

```
data/liked/       # songs you like
data/disliked/    # songs you don't
```

These folders are git-ignored, so your music is never committed.

## Compare approaches (the main event)

```bash
python -m audio_alfred compare \
    --liked data/liked --disliked data/disliked \
    --backends auto \
    --models logreg,svc,random_forest,gradient_boosting \
    --cv 5 --test-size 0.2 \
    --out-report benchmark.csv --out-model models/best.joblib
```

`--backends auto` runs every installed backend plus `combined`. Unavailable backends are
skipped with a note. The command prints a leaderboard, writes `benchmark.csv`, and saves the
single best (backend × model) to `models/best.joblib`.

## Train one specific combination

```bash
python -m audio_alfred train \
    --liked data/liked --disliked data/disliked \
    --features panns --model logreg --out models/taste_model.joblib
```

## Score new songs

```bash
# A single file or a whole folder (recursive):
python -m audio_alfred predict \
    --model models/best.joblib \
    --target /path/to/new_music/ --threshold 0.6 --out predictions.csv
```

Output is a table sorted by `liked_prob` (probability the song is "liked"), with a predicted
`label`. Files that can't be decoded show up as `ERROR` instead of aborting the run.
`--threshold` tunes how eager the "liked" call is.

## How it works

- `audio_io.load_audio` decodes a central 30-second segment (configurable via `--segment-seconds`,
  `0` = whole track) to mono at 22.05 kHz.
- Features are **cached** per file content-hash and backend in `.cache/`, so re-runs are fast.
- Each backend feeds a `StandardScaler → classifier` scikit-learn pipeline, evaluated with
  stratified k-fold cross-validation (+ a held-out test split when there's enough data).
- The saved model bundle records the backend, feature recipe, and library versions so
  prediction reproduces training-time features exactly.

## Troubleshooting

- `doctor` reports **MP3 decode failed** → upgrade soundfile (`pip install -U soundfile`) or
  transcode the offending files to WAV.
- A backend is **skipped** in `compare` → its extra isn't installed (`pip install -e ".[<name>]"`).

## Development

```bash
pytest            # runs on synthetic audio; no MP3s or model downloads required
```

## Limitations

Synthetic tests validate the pipeline plumbing, not real-world taste accuracy — the meaningful
numbers come from running `compare` on your own liked/disliked songs and reading the leaderboard.
