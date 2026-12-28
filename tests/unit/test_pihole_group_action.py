import unittest
from unittest.mock import Mock, patch

from actions import pihole
from tests.fixtures import example_config


class TestPiHoleGroupAction(unittest.TestCase):

    def setUp(self):
        self.config = example_config()["pihole"]
        self.group_name = "BridgeGroupTest"
        self.group_url = (
            "http://127.0.0.1:1/api/groups/BridgeGroupTest"
        )

        self.action = pihole.PiHoleGroupAction(
            self.config,
            {"primary": "fake-password"}
        )

        patcher = patch("actions.pihole.requests.Session")
        self.session_factory = patcher.start()
        self.addCleanup(patcher.stop)

        self.session = (
            self.session_factory.return_value
            .__enter__.return_value
        )

        self.session.post.return_value = self.response({
            "session": {
                "valid": True,
                "sid": "fake-session"
            }
        })

        self.session.put.return_value = self.response({
            "processed": {
                "errors": []
            }
        })

    @staticmethod
    def response(data):
        response = Mock()
        response.json.return_value = data
        return response

    def group_response(self, enabled, name=None, group_id=1):
        return self.response({
            "groups": [
                {
                    "id": group_id,
                    "name": name or self.group_name,
                    "comment": "Preserve this comment",
                    "enabled": enabled
                }
            ]
        })

    def test_enable_group(self):
        self.session.get.side_effect = [
            self.group_response(False),
            self.group_response(True)
        ]

        self.assertTrue(
            self.action.execute(
                self.group_name, True, dry_run=False
            )
        )

        self.session.put.assert_called_once_with(
            self.group_url,
            json={
                "name": self.group_name,
                "comment": "Preserve this comment",
                "enabled": True
            },
            timeout=self.config["request_timeout"]
        )

        self.session.delete.assert_called_once()

    def test_disable_group(self):
        self.session.get.side_effect = [
            self.group_response(True),
            self.group_response(False)
        ]

        self.assertTrue(
            self.action.execute(
                self.group_name, False, dry_run=False
            )
        )

        self.assertFalse(
            self.session.put.call_args.kwargs["json"]["enabled"]
        )

    def test_already_in_desired_state(self):
        self.session.get.return_value = self.group_response(True)

        self.assertTrue(
            self.action.execute(
                self.group_name, True, dry_run=False
            )
        )

        self.session.put.assert_not_called()

    def test_dry_run_does_not_modify_group(self):
        self.session.get.return_value = self.group_response(False)

        self.assertTrue(
            self.action.execute(
                self.group_name, True, dry_run=True
            )
        )

        self.session.get.assert_called()
        self.session.put.assert_not_called()
        self.session.delete.assert_called_once()

    def test_missing_group(self):
        self.session.get.return_value = self.response({
            "groups": []
        })

        self.assertFalse(
            self.action.execute(
                self.group_name, True, dry_run=False
            )
        )

        self.session.put.assert_not_called()
        self.session.delete.assert_called_once()

    def test_reject_default_group(self):
        for name in ("Default", "default", "DEFAULT", " Default "):
            with self.subTest(name=name):
                with self.assertRaises(ValueError):
                    self.action.execute(name, False)

        self.session_factory.assert_not_called()

    def test_reject_default_group_id(self):
        self.session.get.return_value = self.group_response(
            True, group_id=0
        )

        self.assertFalse(
            self.action.execute(
                self.group_name, False, dry_run=False
            )
        )

        self.session.put.assert_not_called()

    def test_reject_non_boolean_state(self):
        with self.assertRaises(ValueError):
            self.action.execute(self.group_name, "true")

        self.session_factory.assert_not_called()

    def test_verification_failure(self):
        self.session.get.side_effect = [
            self.group_response(False),
            self.group_response(False)
        ]

        self.assertFalse(
            self.action.execute(
                self.group_name, True, dry_run=False
            )
        )

        self.session.delete.assert_called_once()

    def test_authentication_failure(self):
        self.session.post.return_value = self.response({
            "session": {
                "valid": False
            }
        })

        self.assertFalse(
            self.action.execute(self.group_name, True)
        )

        self.session.get.assert_not_called()
        self.session.put.assert_not_called()

    def test_group_name_with_spaces(self):
        name = "Social Media"

        self.session.get.return_value = self.group_response(
            True, name=name
        )

        self.assertTrue(
            self.action.execute(name, True, dry_run=False)
        )

        expected_url = (
            "http://127.0.0.1:1/api/groups/Social%20Media"
        )

        self.assertEqual(
            self.session.get.call_args.args[0],
            expected_url
        )

    def test_skips_disabled_instances(self):
        with patch.object(
            self.action, "update_instance"
        ) as update:

            self.assertTrue(
                self.action.execute(self.group_name, True)
            )

            update.assert_called_once_with(
                self.config["instances"][0],
                self.group_name,
                True,
                True
            )

    def test_no_enabled_instances(self):
        self.config["instances"][0]["enabled"] = False

        self.assertFalse(
            self.action.execute(self.group_name, True)
        )

        self.session_factory.assert_not_called()

    def test_one_failure_does_not_prevent_other_instance(self):
        self.config["instances"][1]["enabled"] = True

        with patch.object(
            self.action,
            "update_instance",
            side_effect=[OSError("offline"), None]
        ) as update:

            self.assertFalse(
                self.action.execute(self.group_name, True)
            )

            self.assertEqual(update.call_count, 2)


if __name__ == "__main__":
    unittest.main()