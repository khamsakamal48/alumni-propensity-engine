# Alumni Propensity & Affinity Engine (IIT Bombay DRF)

Find likely donors among IIT Bombay alumni, and score each one on three things:

- **propensity**: will they give?
- **affinity**: to what cause?
- **capacity**: how much to ask?

Leadership must be able to see how every score was reached.

- [Business plan](docs/business-plan.md): the approach, the pipeline and our position on each design choice
- [Parameter inventory](docs/parameter-inventory.md): the 42 parameters, with the data we hold for each
- `recon/`: read-only SQL behind every count in the docs

## How to contribute

- **Ideas, questions, decisions:** open an issue. Open decisions are tracked as issues labelled `decision`.
- **Changes to the docs or SQL:** open a pull request. The parameter inventory is edited only by PR, so every change is reviewed.

## Data rules (DPDP Act 2023)

- Never commit alumni data of any kind: extracts, names, emails, CSV/XLSX files or research briefs. `.gitignore` blocks the usual formats, but you are still responsible for what you add.
- Credentials go in a local `.env` (copy `.env.example`), never in code.
- The logic lives in this repo. The data lives only in the Postgres database.
