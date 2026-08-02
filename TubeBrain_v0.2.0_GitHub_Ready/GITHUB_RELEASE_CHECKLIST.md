# GitHub Release Checklist

- [ ] Use a clean, unlaunched extraction.
- [ ] Confirm no `.venv/` directory exists.
- [ ] Confirm no `data/tubebrain.db` exists.
- [ ] Confirm no generated exports exist.
- [ ] Search for `sk-or-` and confirm only invalid automated-test fixtures exist.
- [ ] Run `RUN_TESTS.ps1`.
- [ ] Launch on Windows with a real personal API key.
- [ ] Save and reload a brain profile.
- [ ] Run at least four tests so EEL2 finishes warmup.
- [ ] Confirm the Functional Operational Experience panel appears.
- [ ] Confirm saving a rating updates project fit without an API call.
- [ ] Confirm a truncated output is not marked complete.
- [ ] Confirm CSV and JSON exports work.
- [ ] Confirm v0.1.x database migration on a backup copy if upgrading.
- [ ] Choose a license intentionally or state that no license is granted.
- [ ] Upload extracted source files to the repository root.
- [ ] Attach the original ZIP and SHA-256 file to GitHub Release `v0.2.0`.
