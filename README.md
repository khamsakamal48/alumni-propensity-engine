# Alumni Propensity & Affinity Engine (IIT Bombay DRF)

Find likely donors among IIT Bombay alumni, and score each one on three things:

- **propensity**: will they give?
- **affinity**: to what cause?
- **capacity**: how much to ask?

Leadership must be able to see how every score was reached.

- [Business plan](docs/business-plan.md): the approach, the pipeline and our position on each design choice
- [Parameter inventory](docs/parameter-inventory.md): the 42 parameters, with the data we hold for each
- `recon/`: read-only SQL behind every count in the docs
- `notebooks/propensity_v1.ipynb`: the v1 model, sections 1-9 of the [v1 plan](docs/v1-plan.html)
- `propensity/`: the engine code the notebook calls (features, leakage checks, models, explanations, outputs)
- `sql/`: the reviewed queries behind every feature

## Running v1

```bash
uv venv ~/.venvs/propensity --python 3.13        # outside Google Drive: Drive cannot hold symlinks
uv pip install --python ~/.venvs/propensity -r requirements.txt
~/.venvs/propensity/bin/python -m ipykernel install --user --name propensity
~/.venvs/propensity/bin/nbstripout --install --attributes .gitattributes   # once per clone
```

Open the notebook with the `propensity` kernel and run all cells. It needs `.env` with both the CRM login and the `ANALYTICS_*` login. Writing to `propensity_analytics` stays off until `WRITE_TO_ANALYTICS = True` in section 9.

## How to contribute

- **Ideas, questions, decisions:** open an issue. Open decisions are tracked as issues labelled `decision`.
- **Changes to the docs or SQL:** open a pull request. The parameter inventory is edited only by PR, so every change is reviewed.

## Signals explorer (for leadership walk-throughs)

```bash
~/.venvs/propensity/bin/python app/server.py      # then open http://127.0.0.1:8765
```

The app shows the model's top picks among non-donors, why each was picked (signal by signal), their capacity, likely cause and who could introduce them. Untick any signal and every score is recomputed instantly, so you can see who rises without it. Use ← → to step through the list in a meeting.

It reads the latest run from `propensity_analytics`, and names from `re_data` (read-only), into memory. It serves this machine only and saves nothing. The page holds personal data: never publish it, host it or change its bind address. Unticking a signal removes that signal's push from the scores; it is not a retrain. To retrain without a signal, add it to `OVERRIDES` in section 4 of the notebook.

## Data rules (DPDP Act 2023)

- Never commit alumni data of any kind: extracts, names, emails, CSV/XLSX files or research briefs. `.gitignore` blocks the usual formats, but you are still responsible for what you add.
- Credentials go in a local `.env` (copy `.env.example`), never in code.
- The logic lives in this repo. The data lives only in the Postgres database.
