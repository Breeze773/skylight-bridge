# Testing Skylight Bridge

Run these commands from the project root with Python 3.14 and the application's
dependencies from requirements.txt installed.

    python -m unittest discover -s tests/unit -t . -v
    python -m unittest discover -s tests/integration -t . -v

## Unit tests

Configuration loading, validation, credential retrieval using temporary files,
Skylight item state mapping, and Pi-hole action orchestration.

## Integration tests

The real monitor, Skylight adapter, and Pi-hole action handler work together.
The Skylight SDK is mocked, and a loopback-only HTTP server implements the
small portion of the Pi-hole v6 API used by the action. Tests use synthetic
IDs, sample domains under .test, and dummy credentials. No real Pi-hole or
Skylight account is contacted. Logs containing simulated errors are expected
in the failure-recovery tests.

These tests assume the application interfaces from the existing v0.1.x
implementation: config.CONFIG_PATH, config.validate_config,
credentials.SECRETS_DIR,
SkylightClient.get_control_states, PiHoleAction.execute/update_instance, and
main.monitor(client, config, handlers). If a local implementation differs,
adapt tests to the actual contract before adding a required CI gate.

## Manual live checks

Move the old interactive scripts here, and rename them from test_*.py to
check_*.py so neither automated test suite discovers them. Run intentionally
from the repository root as modules, e.g.:

    python -m tests.manual.check_pihole

Manual checks may prompt for credentials or contact real infrastructure.
Keep them outside GitHub Actions; use local config and Docker secrets only.
Remove personal IDs and account-specific values before publishing scripts.
