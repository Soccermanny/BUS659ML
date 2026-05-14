<!-- Auto-generated guidance for AI coding agents working in this repository -->
# Copilot instructions (repo-specific)

Purpose: short, actionable notes to help an AI agent be productive in this codebase.

- **Big picture**: This workspace contains course materials and a small FastAPI backend used for demos.
  - `Adjustable Website.py` is the main FastAPI app (BuildPrice API). It initializes a Postgres schema and seeds sample data on startup.
  - Most other artifacts are Jupyter notebooks (`*.ipynb`) under the project root and `lab_code/` and `problem_sets/`.
  - Datasets live in `datasets/` as CSVs used by notebooks and labs.

- **Quick dev setup (Windows PowerShell)**:
  - Activate a venv (example): `./bus_659_env/Scripts/Activate.ps1` or the created `.venv` with `.\.venv\Scripts\Activate.ps1`.
  - Install deps: `pip install -r requirements_linreg.txt` (file at repo root).
  - Environment variables: the API reads `.env` (DB_HOST, DB_PORT, DB_NAME, DB_USER, DB_PASSWORD, REDIS_HOST, REDIS_PORT). Populate these before starting DB-backed services.

- **Run the API (dev)**:
  - From repository root run (works despite the space in filename):
    - `python "Adjustable Website.py"` — this file contains an `if __name__ == '__main__'` block that starts Uvicorn on port `3001`.
    - Or use Uvicorn directly: `uvicorn --app-dir . "Adjustable Website:app" --reload --port 3001`
  - On startup the app runs `init_database()` and `seed_database()` (creates tables, uses `pg_trgm` indexes and inserts sample data). Running the app requires a reachable PostgreSQL instance and optional Redis for caching.

- **Database specifics (important)**:
  - Schema is created in `Adjustable Website.py` and uses Postgres: `JSONB`, `GIN` indexes, `pg_trgm` extension, and `gen_random_uuid()` for primary keys.
  - Ensure the DB has the necessary extensions (e.g., `pg_trgm` and whichever extension provides `gen_random_uuid()` such as `pgcrypto` or appropriate UUID extension).
  - The seed step will insert suppliers, materials, and listings — avoid re-running against production DBs.

- **Patterns & conventions observed**:
  - API is FastAPI with explicit startup event handlers (`@app.on_event('startup')`) used to perform DB setup and seeding.
  - Logging is used extensively (do not replace with prints). Look for `logger.info()` / `logger.error()` usage.
  - Filenames may contain spaces (e.g., `Adjustable Website.py`): always quote paths in commands.
  - Notebooks are the canonical analytical artifacts. Prefer adding small Python modules/scripts for reusable logic rather than modifying many notebooks.

- **What to look at when changing behavior**:
  - `Adjustable Website.py` — main API, DB schema, and seeding logic.
  - `datasets/` — CSVs referenced by labs and notebooks.
  - `lab_code/` and `problem_sets/` — examples and exercises; mirror their patterns when adding new analysis notebooks.

- **Safe-edit rules for AI agents (do not guess)**:
  - Never run DB-modifying code against production DBs. If unsure, assume a local dev DB.
  - Preserve notebook content unless asked to refactor into small scripts; do not unilaterally convert notebooks to scripts.
  - When adding or editing code that changes API behavior, update the `docs_url` and add a short README or comment explaining the change.

- **Suggested small tasks for verification**:
  - Start the API locally with a local Postgres and Redis, verify `/api/health` and `/api/search` endpoints work.
  - Create a small script that reads `datasets/movies_dataset.csv` and prints the top 5 rows (to demonstrate dataset usage).

If anything here is unclear or you want more detail (e.g., exact DB extension names or preferred virtualenv location), tell me which area to expand and I will update this file.
