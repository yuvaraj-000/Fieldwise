# Fieldwise — Farm intelligence app

A Flask app that brings soil screening, crop recommendations, weather outlooks, leaf-disease screening, a multilingual farming assistant, saved reports, cost records, charts, and PDF downloads into one workspace.

## Run the app

Use Python 3.11 for the included crop model and MobileNetV2 leaf model. The scikit-learn version is pinned to match the bundled Random Forest artifact.

```bash
python3.11 -m venv .venv
source .venv/bin/activate       # Windows PowerShell: .venv\Scripts\Activate.ps1
python -m pip install -c constraints-disease.txt -r requirements-disease.txt
python train_crop_model.py
python app.py
```

Open http://127.0.0.1:5000 and create an account. Each account has its own saved reports and cost records. The crop model and evaluation metrics are written to `models/` from the included labelled `crop_recommendation.csv` dataset. The included PlantVillage MobileNetV2 model is ready for local leaf-image screening.

## What is included

1. **Website:** responsive home page, navigation, and English, Tamil, and Hindi selection.
2. **Soil:** validates N, P, K, and pH; marks general low, balanced, or high nutrient screening bands; saves a report.
3. **Crop prediction:** Random Forest trained from the included 2,200-row, 22-crop dataset; removes missing rows, uses a stratified 80/20 holdout, reports accuracy, returns top three crops, and shows SHAP feature contributions (with model feature importance as fallback). The bundled model scored 99.32% on its stratified 20% holdout; this does not estimate field performance.
4. **Weather:** retrieves geocoded five-day temperature, humidity, rainfall, and rain probability from Open-Meteo; makes simple planning suggestions and saves the outlook.
5. **Leaf disease:** accepts a JPG/PNG/WebP image and runs the included MobileNetV2 model fine-tuned on PlantVillage, returning a predicted class, confidence, and prevention guidance.
6. **AI assistant:** answers in English, Tamil, or Hindi through the OpenAI Responses API when `OPENAI_API_KEY` is set. Without a key, it shows local guided-mode help.
7. **Dashboard:** password-hashed local accounts, per-user reports, farm-cost entries, interactive cost chart, and PDF report downloads.

## Optional GPT setup

Set environment variables before launching the app:

```bash
export OPENAI_API_KEY="your-key"
export OPENAI_MODEL="gpt-4.1-mini"
export FLASK_SECRET_KEY="a-long-random-secret"
```

The assistant does not replace advice from a local agricultural extension service. Avoid entering personal or sensitive information in prompts.

## Disease model

The bundled `models/plant_disease.keras` is a MobileNetV2 model fine-tuned on PlantVillage with 38 classes. Its ordered labels are in `models/plant_disease_labels.json`. The published model is available under an MIT license on [Hugging Face](https://huggingface.co/ashikaasriarun/MobileNet-V2-PlantVillage); the companion class mapping and license are included in `models/`. See the model card and the PlantVillage dataset terms before redistribution or commercial use. The app predicts a class and confidence locally.

To train a replacement model on your own labelled image folders, use Python 3.11/3.12 and place images at `data/plantvillage/<class-name>/...`, then run `python train_plant_disease.py`. It uses ImageNet MobileNetV2 transfer learning and writes model and class-label files into `models/`. Evaluate any replacement model on an independent test set and local field images before relying on predictions. The app presents image results as screening guidance only.

## Data and guidance limits

- Crop labels and measurements come from the public [Crop Recommendation dataset mirror](https://github.com/the-amazing-atharva/Crop-Recommendation/blob/main/Crop_recommendation.csv). The model’s held-out score measures this dataset split, not field performance or crop yield.
- The soil bands are broad screening ranges, not a fertilizer prescription. Interpretation depends on local lab method, soil type, crop, and region.
- Weather guidance is generated from forecast values and should be checked against local alerts.
- The included disease model is trained on PlantVillage images; results may be less reliable on field photos. Validate locally and confirm disease with a plant-health specialist before treatment.
- The local SQLite database is suitable for a single-machine development setup. Add production deployment hardening, HTTPS, CSRF protection, backups, and a managed database before exposing it publicly.
# Fieldwise
# Fieldwise
# Fieldwise
# Fieldwise
