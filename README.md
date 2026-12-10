# DaamCheck

**Fair retail price estimation for Bangladesh · CSE 466 — Fall 2026 · East Delta University**

Given a commodity, date and wholesale range in BDT/kg, DaamCheck estimates the same-day retail midpoint. Add a shop’s quote to compare it with an empirical price band. The app uses a saved gradient boosting pipeline and a local SQLite database.

**Live demo:** [https://daamcheckedu.pythonanywhere.com](https://daamcheckedu.pythonanywhere.com)

The project repository supersedes the proposal’s initial `npcnunez8-ship-it` placeholder. [DaamCheck on GitHub](https://github.com/233019712-jpg/cse466-daamcheck)

## Team

- **Tahsin Mahmud Rifat** — data cleaning, the 15-question EDA, the six static charts, and the Data Story views with two interactive Plotly charts.
- **Nazifa Tarannum Oishy** — ML pipeline (`predictor/feature_engineering.py`, `notebooks/02_ml_modeling.ipynb`), chronological and fresh-data evaluation (`notebooks/03_fresh_eval.ipynb`), the saved `.joblib` artifact, and the Model Card.
- **Amir Hossain Arafat** — Django backend architecture, the three database models, custom admin, accounts and roles, `predictor/ml_engine.py` integration, single and CSV batch prediction (`predictor/batch_service.py`), testing, and GitHub management.

## Data and evaluation

The historical series covers Chickpea, Cucumber, Garlic Local, Green Chilli and Sweet Pumpkin. Four zero-retail observations were removed from 8,895 source records, leaving 8,891 for analysis. The source is Ahmed et al., *AgriPriceBD*, Mendeley Data V1 (2026), licensed CC BY 4.0. [Dataset and DOI 10.17632/bkmxnrn3hn.1](https://doi.org/10.17632/bkmxnrn3hn.1)

The independent fresh dataset contains 65 DAM observations from Karwan Bazar across 13 dates between September 10 and December 8, 2026. Wholesale quintal quotes were converted to BDT/kg. Training-only rolling validation selected the model. Its chronological test MAE was **6.71 BDT/kg**; the full-data production refit scored **8.63 BDT/kg** on the fresh observations.

## Quickstart

Allow about 15 minutes for the grading walkthrough with Python 3.12 and Git available. First-time package download times vary. The processed CSVs, charts and fitted model are included.

1. **Clone the project.**

   ```sh
   git clone https://github.com/233019712-jpg/cse466-daamcheck.git
   cd cse466-daamcheck
   ```

2. **Create and activate a Python 3.12 environment.** On Windows run `py -3.12 -m venv venv`. On macOS/Linux run `python3.12 -m venv venv`. If `python --version` already reports 3.12, `python -m venv venv` also works.

   - Windows Command Prompt: `venv\Scripts\activate`
   - Windows PowerShell: `.\venv\Scripts\Activate.ps1`
   - macOS/Linux: `source venv/bin/activate`

   If PowerShell blocks activation, run `Set-ExecutionPolicy -Scope Process Bypass` in the current PowerShell window and retry, or use Command Prompt.

3. **Install the runtime dependencies for grading.**

   ```sh
   python -m pip install -r requirements-deploy.txt
   ```

   To rerun the Jupyter notebooks, also install the full environment with `python -m pip install -r requirements.txt`. Pip applies the platform markers automatically.

4. **Create local settings.** On a fresh clone, use `copy .env.example .env` on Windows or `cp .env.example .env` on macOS/Linux. Generate and insert a random Django secret with this command; it replaces the example placeholder without printing the key.

   ```sh
   python -c "from pathlib import Path; from django.core.management.utils import get_random_secret_key; p=Path('.env'); p.write_text(p.read_text().replace('replace-with-your-django-secret-key',get_random_secret_key()))"
   ```

5. **Create the SQLite schema.**

   ```sh
   python manage.py migrate
   ```

6. **Load prices.** This imports 8,891 historical rows from `data/processed/` and 65 fresh rows from `data/fresh/`. Re-running updates existing records. The ignored `data/raw/` directory is needed only for reproducing the raw audit and cleaning.

   ```sh
   python manage.py load_price_data
   ```

7. **Optionally create an administrator** with `python manage.py createsuperuser`.

8. **Start the development server** with `python manage.py runserver`. Open the [home dashboard](http://127.0.0.1:8000/).

## Grading walkthrough

- Explore six historical findings and two filterable Plotly charts backed by SQLite. The interactive charts load Plotly from a CDN. [Data story](http://127.0.0.1:8000/analysis/story/)
- Register a General User to check one price, inspect its out-of-fold calibrated band, and search your personal history. Market Analysts also have access to yearly commodity summaries. For demonstration convenience, the registration form lets you choose your own role; in production, Market Analyst accounts would require administrator approval. [Registration](http://127.0.0.1:8000/accounts/register/) · [Single prediction](http://127.0.0.1:8000/predict/) · [History](http://127.0.0.1:8000/predict/history/) · [Analyst insights](http://127.0.0.1:8000/analysis/analyst-insights/)
- Upload `data/fresh/fresh_demo_batch_upload.csv` to evaluate all 65 quotes. Inspect errors and band coverage, then download the UTF-8 audit CSV. [Batch prediction](http://127.0.0.1:8000/predict/batch/)
- Inspect model selection, holdout results and fresh-data limitations. Administrators can inspect saved records in Django admin. [Model card](http://127.0.0.1:8000/predict/model-card/) · [Admin](http://127.0.0.1:8000/admin/)

## Verification

```sh
python manage.py check
python manage.py test
python manage.py collectstatic --noinput
```

The integration suite uses a temporary test database, the real saved estimator and the bundled CSVs. Static collection writes to the ignored `staticfiles/` directory.

## Repository layout

```text
accounts/              Registration, profiles and role-based access
analysis/              Price records, loader, dashboard, story and chart APIs
daamcheck_project/     Settings, root URLs, WSGI/ASGI and integration tests
predictor/             Inference, single and batch workflows, history and model card
  ml_models/           Saved joblib estimator and evaluation metadata
data/
  processed/           Clean historical CSV
  fresh/               DAM evidence, parsed records and batch demo
notebooks/             Executed EDA, modeling and fresh-data evaluations
outputs/charts/        Nine PNG figures
scripts/               Audit, cleaning, parsing and evaluation summaries
static/                Project CSS and chart JavaScript
templates/             Shared layout and application pages
manage.py              Django command entry point
PROGRESS.md            Annex C weekly progress log
requirements.txt       Full local environment
requirements-deploy.txt Web and inference dependencies
```
