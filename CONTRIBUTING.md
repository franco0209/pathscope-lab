# Contributing

Thanks for your interest in PathScope. The project is in early development, so please open an
issue to discuss a change before sending a large pull request.

## Setup

```bash
uv sync
```

## Before submitting

All of these must pass; CI runs them on Linux, Windows and macOS.

```bash
uv run ruff check .
uv run mypy
uv run pytest
```

## Conventions

- **Language:** code, comments, docstrings, error messages and documentation are in English.
- **Typing:** the code base is checked with `mypy --strict`. Public functions are fully typed.
- **Scientific code:** every model or correction needs a test against published values or a
  hand-computed reference, and must state its source (document, section and equation number) and range of validity in its
  docstring and in its page under `docs/modules/`, and add the source to
  [docs/references.md](docs/references.md), saying whether it was checked against the document
  itself.
- **Separation of concerns:** scientific logic lives in `pathscope` and must not depend on any
  UI, API or CLI layer.
- **Documentation:** a new module comes with a page in `docs/modules/`, and user-visible changes
  are recorded in [CHANGELOG.md](CHANGELOG.md).
- **Commits:** short imperative subject line (for example, `Add Okumura-Hata model`).
