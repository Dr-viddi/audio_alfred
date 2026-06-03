#!/usr/bin/env bash
# One-shot installer for a clean machine / container.
# Installs the core package (handcrafted-feature path). For the deep-embedding
# backends run, e.g.:  pip install -e ".[all]"   (or .[panns] / .[openl3] / .[mert])
set -euo pipefail

python -m pip install --upgrade pip
pip install -e ".[dev]"

echo
echo "Running environment self-check (audio_alfred doctor)..."
python -m audio_alfred doctor || echo "WARNING: doctor reported issues (see above)."
