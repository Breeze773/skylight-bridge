import unittest

import config
from tests.fixtures import example_config


class TestGroupConfig(unittest.TestCase):

    def setUp(self):
        self.data = example_config()

        self.control = self.data["controls"][0]
        self.control["action"] = "pihole_group_toggle"
        self.control["parameters"] = {
            "group_name": "BridgeGroupTest"
        }

    def test_valid_group_action(self):
        config.validate_config(self.data)

    def test_missing_group_name(self):
        self.control["parameters"] = {}

        with self.assertRaises(ValueError):
            config.validate_config(self.data)

    def test_empty_group_name(self):
        for name in ("", "   "):
            with self.subTest(name=name):
                self.control["parameters"]["group_name"] = name

                with self.assertRaises(ValueError):
                    config.validate_config(self.data)

    def test_non_string_group_name(self):
        for name in (123, None, True, []):
            with self.subTest(name=name):
                self.control["parameters"]["group_name"] = name

                with self.assertRaises(ValueError):
                    config.validate_config(self.data)

    def test_reject_default_group(self):
        for name in ("Default", "default", "DEFAULT"):
            with self.subTest(name=name):
                self.control["parameters"]["group_name"] = name

                with self.assertRaises(ValueError):
                    config.validate_config(self.data)

    def test_group_name_with_spaces(self):
        self.control["parameters"]["group_name"] = "Social Media"

        config.validate_config(self.data)

    def test_existing_domain_action_remains_valid(self):
        config.validate_config(example_config())


if __name__ == "__main__":
    unittest.main()