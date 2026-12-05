import os
from pathlib import Path
from getpass import getpass

SECRETS_DIR = Path("/run/secrets")


def get_credential(secret_name, prompt, hidden=True):
    secret_path = SECRETS_DIR / secret_name

    if secret_path.is_file():
        value = secret_path.read_text(
            encoding="utf-8"
        ).rstrip("\r\n")

        if not value:
            raise RuntimeError(
                f"Secret is empty: {secret_name}"
            )

        return value

    if os.getenv("CREDENTIAL_MODE", "interactive") == "secrets":
        raise RuntimeError(
            f"Required Docker secret missing: {secret_name}"
        )

    value = getpass(prompt) if hidden else input(prompt)

    if not value:
        raise ValueError(
            f"Credential cannot be empty: {secret_name}"
        )

    return value