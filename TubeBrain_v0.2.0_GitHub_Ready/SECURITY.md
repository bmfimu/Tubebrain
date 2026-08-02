# Security and Privacy

## API keys

TubeBrain verifies a normal OpenRouter model-call key before storing it in memory.

The key is:

- held only in the running Python process;
- associated with a random local session ID;
- cleared when the process closes;
- not stored in SQLite;
- not stored in brain profiles;
- not included in CSV/JSON exports;
- not committed to the GitHub package.

## Local binding

TubeBrain binds to `127.0.0.1`, not all network interfaces.

## Local request protection

State-changing API requests require:

- a same-origin request;
- the `X-TubeBrain-Request: 1` header;
- local Flask session state.

## Stored content

The database stores:

- brain profiles without API keys;
- prompts;
- responses;
- usage;
- ratings;
- EEL2 states;
- functional operational-experience summaries.

Do not enter sensitive data unless you understand both local storage and the selected provider's policies.

## GitHub hygiene

`.gitignore` excludes:

- `.venv/`;
- `.env`;
- SQLite databases and sidecar files;
- generated exports;
- caches and logs.

Upload a clean, unlaunched extraction to GitHub.

## EEL2 and experience claims

TubeBrain's functional operational-experience panel is deterministic local software interpretation. It does not prove biological feeling, consciousness, emotion, or sentience.
