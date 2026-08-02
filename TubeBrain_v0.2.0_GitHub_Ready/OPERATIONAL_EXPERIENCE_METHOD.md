# Functional Operational Experience Method

TubeBrain v0.2.0 adds a deterministic local interpretation layer above the real run metrics and EEL2 state.

It uses no additional provider calls.

## Dimensions

- **Normalized activation** — median and peak absolute EEL2 `rho` across selected live channels.
- **Operational workload** — output-cap use and end-to-end response time.
- **Responsiveness** — complete response return time, explicitly not time to first token.
- **Context pressure** — prompt-token size, prompt share, and prompt-token normalized activation.
- **Output pressure** — completion tokens relative to configured maximum and truncation.
- **Completion integrity** — complete versus truncated/incomplete.
- **Relational stability** — EEL2 movement band, field distance, and short-window trend.
- **Adaptation pattern** — completion combined with Stable, Moving, or Reorganizing state.
- **Productive efficiency** — completion and human rating, with timing/cost evidence.
- **Project fit** — human usefulness rating, completion, truncation, and EEL2 context.

## Important separation

Human rating is not inserted retroactively into the EEL2 state. EEL2 describes the provider operation. Human rating is a later evaluation used by the project-fit interpretation.

## Example profiles

- `WELL_MATCHED_SETTLED`
- `HEAVY_BUT_PRODUCTIVE`
- `PRODUCTIVE_ADJUSTMENT`
- `SETTLED_EXECUTION`
- `OUTPUT_LIMIT_STRAIN`
- `STRAINED_REORGANIZATION`
- `BASELINE_LEARNING`
- `MIXED_OPERATIONAL_STATE`

## Scientific and product limitation

These are transparent software heuristics that summarize measured operational evidence. They are not clinical, biological, psychological, or consciousness classifications.
