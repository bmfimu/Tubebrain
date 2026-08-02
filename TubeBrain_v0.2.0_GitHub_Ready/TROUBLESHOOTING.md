# Troubleshooting

## HTTP 401 / User not found

OpenRouter rejected the key. Create a current normal model-call API key and reconnect. Management or provisioning keys cannot make model completion calls.

## Python is not found

Install Python 3.10+ and enable the installer option to add Python to PATH.

## Port 8766 is occupied

The PowerShell launcher searches for an available port from 8766 upward.

## Browser does not open

Read the local address shown in PowerShell and open it manually.

## EEL2 says Calibrating

The first operation has no rate interval. TubeBrain needs three valid intervals before it freezes reference scales and constructs the full relational field.

## EEL2 says Reorganizing

The directed relational field changed substantially. This is not automatically an error. Model changes, different tasks, context pressure, long output, truncation, or adaptation can all cause reorganization.

## Project fit says Needs Human Rating

Save a 1–5 quality rating. TubeBrain recalculates project fit locally without another provider call.

## Old runs show “Unnamed brain”

These records were created before v0.2.0 and were migrated safely. New runs use the named brain profile.

## Resetting history

Reset deletes run history and EEL2 calibration but preserves saved brain profiles.
