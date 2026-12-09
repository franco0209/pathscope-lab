# Architecture

## Principles

1. **The science is independent of any interface.** The `pathscope` package has no knowledge of
   a CLI, an API or a UI. Those layers will only call into it. This keeps the core testable on
   its own and reusable from scripts and notebooks.
2. **Correctness is tested.** Models and corrections are checked against published values or
   hand-computed references. Fitting procedures are checked against synthetic data with known
   parameters.
3. **Reproducibility.** The same configuration and the same input data must give the same
   result.
4. **Explicit validity.** Empirical models declare the range in which they are valid, and the
   tool will warn when they are used outside it.

## Current layout

```
src/pathscope/
├── __init__.py          Public API
├── schema.py            Campaign config and CSV schemas, validation errors
├── ingest.py            Load, validate and join a campaign
├── link.py              Link budget and path loss
├── preprocess.py        RSSI correction and spatial averaging
├── fit.py               Log-distance least squares and censored (Tobit) fit
├── evaluate.py          Model comparison and spatial cross-validation
├── synthetic.py         Synthetic data and synthetic campaigns
└── models/
    ├── __init__.py
    └── free_space.py    Free-space path loss
tests/                   pytest suite
docs/                    This documentation
```

## Target layout

```
pathscope/
├── src/pathscope/       Core library (this package)
├── cli/                 Command line interface
├── api/                 FastAPI service exposing the core
├── web/                 React + TypeScript front end
├── desktop/             Tauri shell
└── firmware/            PlatformIO + RadioLib firmware for the test boards
```

The CLI, API and UI are planned and not part of the repository yet. See the
[roadmap](roadmap.md).
