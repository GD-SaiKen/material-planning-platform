# Repository Guidelines

## Project Structure & Module Organization

- `app/main.py` is the web and CLI entry point. Core calculation code lives in `app/build_capacity.py`.
- `app/server/` contains configuration, HTTP routing, API use cases, module registration, path validation, and engine orchestration.
- `app/engines/` holds independent business engines (`reply`, `shortage`, `month_plan`, and `kanban`) plus required vendor assets. Preserve the `--file`, `--opt`, and `--result-json` contract.
- `app/web/` contains the framework-free ES5 frontend. `tests/` contains the standard-library `unittest` suite. `scripts/` contains operational utilities, and `docs/` contains architecture and deployment notes.
- Runtime files belong under `data/` and are ignored by Git. Do not commit source workbooks, generated output, logs, or local configuration.

## Build, Test, and Development Commands

Install dependencies with `python -m pip install -r requirements.txt`. Start locally with `python app/main.py`, or use `python app/main.py --no-browser --port 8082` for a non-interactive session. Run the standalone engine with `python app/main.py --cli ...` or `python app/build_capacity.py --inbox <directory>`.

Run all tests from the repository root with `python -m unittest discover -s tests -v`. For a deployment smoke test, use `docker compose up -d --build` and inspect `docker compose logs -f`.

## Coding Style & Naming Conventions

Use Python 3, four-space indentation, UTF-8 source files, and readable `snake_case` names. Keep server layers separated and preserve engine JSON behavior. Frontend code must remain dependency-free ES5 with no inline scripts or styles. Use lowercase `snake_case` for Python modules and descriptive names for frontend views.

## Testing Guidelines

Tests use `unittest` and are named `test_*.py`, with methods named `test_<behavior>`. Add regression coverage for changed API, path, engine, or browser-compatibility behavior. Run the complete suite before submitting changes. Keep temporary workbooks and directories isolated from `data/`.

## Commit & Pull Request Guidelines

Use short imperative subjects with the established prefix style, such as `feat:`, `fix:`, or `chore:`, followed by a focused description. Pull requests should explain the behavior change, list validation commands and results, link a relevant issue or deployment note, and include screenshots for frontend changes. Call out Docker, runtime configuration, Excel behavior, and generated asset changes.

## Security & Configuration Tips

The service has no authentication. Keep default binding on `127.0.0.1`, or expose it only to a trusted network. Validate file paths through existing server helpers, keep uploads in `data/inbox`, and keep generated files in `data/output`.
