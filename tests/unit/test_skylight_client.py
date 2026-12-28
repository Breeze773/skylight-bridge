import unittest
from types import SimpleNamespace
from unittest.mock import AsyncMock

from skylight_client import SkylightClient


class TestSkylightClient(unittest.IsolatedAsyncioTestCase):
    async def test_returns_checked_and_unchecked_items(self):
        sdk = AsyncMock()
        sdk.get_list.return_value = SimpleNamespace(items=[
            SimpleNamespace(id=300, completed=True),
            SimpleNamespace(id="301", completed=False),
        ])
        client = SkylightClient(sdk, "100", "200")

        self.assertEqual(
            await client.get_control_states(),
            {"300": True, "301": False},
        )
        sdk.get_list.assert_awaited_once_with("100", "200")

    async def test_ignores_invalid_completion_states(self):
        sdk = AsyncMock()
        sdk.get_list.return_value = SimpleNamespace(items=[
            SimpleNamespace(id=300, completed=None),
            SimpleNamespace(id=301, completed="false"),
            SimpleNamespace(id=302, completed=False),
        ])
        client = SkylightClient(sdk, "100", "200")
        self.assertEqual(await client.get_control_states(), {"302": False})

    async def test_propagates_api_error_to_monitor(self):
        sdk = AsyncMock()
        sdk.get_list.side_effect = OSError("simulated network error")
        client = SkylightClient(sdk, "100", "200")
        with self.assertRaises(OSError):
            await client.get_control_states()
