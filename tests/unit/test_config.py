import json
import tempfile
import unittest
from copy import deepcopy
from pathlib import Path
from unittest.mock import patch

import config
from tests.fixtures import example_config


class TestConfig(unittest.TestCase):
    def test_loads_valid_config(self):
        expected = example_config()
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / "config.json"
            path.write_text(json.dumps(expected), encoding="utf-8")
            with patch.object(config, "CONFIG_PATH", path):
                self.assertEqual(config.load_config(), expected)

    def test_rejects_duplicate_control_id(self):
        data = example_config()
        data["controls"].append(deepcopy(data["controls"][0]))
        with self.assertRaises(ValueError):
            config.validate_config(data)

    def test_rejects_non_positive_poll_interval(self):
        for interval in (0, -10):
            with self.subTest(interval=interval):
                data = example_config()
                data["skylight"]["poll_interval"] = interval
                with self.assertRaises(ValueError):
                    config.validate_config(data)

    def test_rejects_non_boolean_dry_run(self):
        data = example_config()
        data["settings"]["dry_run"] = "true"
        with self.assertRaises(ValueError):
            config.validate_config(data)

    def test_rejects_unsupported_control_type(self):
        data = example_config()
        data["controls"][0]["type"] = "unknown"
        with self.assertRaises(ValueError):
            config.validate_config(data)

    def test_missing_required_skylight_setting(self):
        data = example_config()
        del data["skylight"]["frame_id"]
        with self.assertRaises(ValueError):
            config.validate_config(data)
