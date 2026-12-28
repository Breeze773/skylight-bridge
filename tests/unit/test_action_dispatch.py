import unittest
from unittest.mock import Mock

from main import execute_action


class TestActionDispatch(unittest.IsolatedAsyncioTestCase):

    def setUp(self):
        self.domain_handler = Mock()
        self.group_handler = Mock()

        self.domain_handler.execute.return_value = True
        self.group_handler.execute.return_value = True

        self.handlers = {
            "pihole_domain_block": self.domain_handler,
            "pihole_group_toggle": self.group_handler
        }

    async def test_dispatch_domain_action(self):
        control = {
            "action": "pihole_domain_block",
            "parameters": {
                "domains": ["example.test"]
            }
        }

        result = await execute_action(
            control, True, self.handlers, False
        )

        self.assertTrue(result)

        self.domain_handler.execute.assert_called_once_with(
            ["example.test"],
            True,
            dry_run=False
        )

        self.group_handler.execute.assert_not_called()

    async def test_dispatch_group_action(self):
        control = {
            "action": "pihole_group_toggle",
            "parameters": {
                "group_name": "BridgeGroupTest"
            }
        }

        result = await execute_action(
            control, True, self.handlers, False
        )

        self.assertTrue(result)

        self.group_handler.execute.assert_called_once_with(
            "BridgeGroupTest",
            True,
            dry_run=False
        )

        self.domain_handler.execute.assert_not_called()

    async def test_group_action_dry_run(self):
        control = {
            "action": "pihole_group_toggle",
            "parameters": {
                "group_name": "BridgeGroupTest"
            }
        }

        await execute_action(
            control, False, self.handlers, True
        )

        self.group_handler.execute.assert_called_once_with(
            "BridgeGroupTest",
            False,
            dry_run=True
        )

    async def test_unsupported_action(self):
        control = {
            "action": "unsupported_action",
            "parameters": {}
        }

        with self.assertRaises(ValueError):
            await execute_action(
                control, True, self.handlers, False
            )

        self.domain_handler.execute.assert_not_called()
        self.group_handler.execute.assert_not_called()

    async def test_group_action_failure_propagates(self):
        self.group_handler.execute.return_value = False

        control = {
            "action": "pihole_group_toggle",
            "parameters": {
                "group_name": "BridgeGroupTest"
            }
        }

        result = await execute_action(
            control, True, self.handlers, False
        )

        self.assertFalse(result)


if __name__ == "__main__":
    unittest.main()