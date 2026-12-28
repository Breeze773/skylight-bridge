import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import credentials


class TestCredentials(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.secrets = Path(directory.name)
        patcher = patch.object(credentials, "SECRETS_DIR", self.secrets)
        patcher.start()
        self.addCleanup(patcher.stop)

    def test_reads_secret_without_prompt(self):
        (self.secrets / "test_secret").write_text(
            "fake-value\n", encoding="utf-8"
        )
        with patch.dict(os.environ, {"CREDENTIAL_MODE": "secrets"}):
            with patch("credentials.getpass") as prompt:
                result = credentials.get_credential("test_secret", "Password: ")
                self.assertEqual(result, "fake-value")
                prompt.assert_not_called()

    def test_missing_secret_fails_without_prompt(self):
        with patch.dict(os.environ, {"CREDENTIAL_MODE": "secrets"}):
            with patch("credentials.getpass") as prompt:
                with self.assertRaises(RuntimeError):
                    credentials.get_credential("missing", "Password: ")
                prompt.assert_not_called()

    def test_empty_secret_fails(self):
        (self.secrets / "empty").write_text("\n", encoding="utf-8")
        with patch.dict(os.environ, {"CREDENTIAL_MODE": "secrets"}):
            with self.assertRaises(RuntimeError):
                credentials.get_credential("empty", "Password: ")

    def test_interactive_password(self):
        with patch.dict(os.environ, {"CREDENTIAL_MODE": "interactive"}):
            with patch("credentials.getpass", return_value="fake-password"):
                self.assertEqual(
                    credentials.get_credential("missing", "Password: "),
                    "fake-password",
                )

    def test_interactive_email(self):
        with patch.dict(os.environ, {"CREDENTIAL_MODE": "interactive"}):
            with patch("builtins.input", return_value="test@example.test"):
                self.assertEqual(
                    credentials.get_credential("missing", "Email: ", hidden=False),
                    "test@example.test",
                )
