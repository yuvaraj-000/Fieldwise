#!/bin/zsh
set -e
cd "$(dirname "$0")"
if ! command -v python3.11 >/dev/null 2>&1; then
  echo "Fieldwise needs Python 3.11 for the included leaf disease model. Install Python 3.11, then open this file again."
  read -r "?Press Return to close..."
  exit 1
fi
if [ ! -d .venv ]; then python3.11 -m venv .venv; fi
source .venv/bin/activate
if ! python -c 'import flask, tensorflow' >/dev/null 2>&1; then
  python -m pip install -c constraints-disease.txt -r requirements-disease.txt
fi
if [ ! -f models/crop_model.joblib ]; then python train_crop_model.py; fi
python app.py
