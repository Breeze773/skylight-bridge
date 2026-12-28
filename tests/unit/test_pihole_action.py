import unittest
from unittest.mock import patch

from actions.pihole import PiHoleAction
from tests.fixtures import example_config


class TestPiHoleAction(unittest.TestCase):
    def setUp(self):
        self.config = example_config()["pihole"]
        self.domains = ["example.test"]
        self.action = PiHoleAction(self.config, {"primary": "fake-password"})

    def test_skips_disabled_instances(self):
        with patch.object(self.action, "update_instance") as update:
            self.assertTrue(self.action.execute(self.domains, True, dry_run=True))
            update.assert_called_once_with(
                self.config["instances"][0], self.domains, True, True
            )

    def test_rejects_non_boolean_state(self):
        with self.assertRaises(ValueError):
            self.action.execute(self.domains, "true")

    def test_no_enabled_instances_is_unsuccessful(self):
        self.config["instances"][0]["enabled"] = False
        with patch.object(self.action, "update_instance") as update:
            self.assertFalse(self.action.execute(self.domains, True))
            update.assert_not_called()

    def test_one_failure_does_not_prevent_other_instance(self):
        self.config["instances"][1]["enabled"] = True
        with patch.object(
            self.action, "update_instance", side_effect=[OSError("offline"), None]
        ) as update:
            self.assertFalse(self.action.execute(self.domains, True))
            self.assertEqual(update.call_count, 2)

    def test_all_enabled_instances_succeed(self):
        self.config["instances"][1]["enabled"] = True
        with patch.object(self.action, "update_instance") as update:
            self.assertTrue(self.action.execute(self.domains, False))
            self.assertEqual(update.call_count, 2)
