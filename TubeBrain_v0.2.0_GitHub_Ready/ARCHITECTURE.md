# TubeBrain v0.2.0 Architecture

```text
Browser UI
  -> local Flask API
      -> session-memory OpenRouter key
      -> local brain profiles (no secrets)
      -> OpenRouter provider adapter
      -> real provider response and usage
      -> SQLite run record
      -> EEL2 operational relational state
      -> deterministic local functional-experience interpretation
      -> history / comparison / CSV / JSON export
```

## Components

- `app.py` — local API, session key handling, run orchestration, continuation, rating, export.
- `tubebrain/provider.py` — OpenRouter key validation, model catalog, completion calls, cost handling.
- `tubebrain/eel2.py` — measured vector, rate, scale freeze, forward field, inverse field, branches, distance.
- `tubebrain/experience.py` — deterministic operational-experience interpretation with zero provider calls.
- `tubebrain/storage.py` — schema migration, brain profiles, runs, comparison, export.
- `tubebrain/prompts.py` — project-type instructions.
- `templates/index.html` / `static/*` — local user interface.

## Trust boundary

The OpenRouter key is stored only in the server process memory under a random local session ID. Brain profiles store model and instruction configuration but never the key.

## EEL2 boundary

EEL2 is calculated after the provider call from measured operation data. The connected model does not see its current post-run EEL2 state.
