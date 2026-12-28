"""Exercise the real monitor, Skylight adapter and Pi-hole HTTP action."""
import asyncio
import os
import unittest
from copy import deepcopy
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

import main
from actions.pihole import PiHoleAction, PiHoleGroupAction
from skylight_client import SkylightClient
from tests.fixtures import example_config
from tests.integration.fake_pihole import fake_pihole


DOMAINS = ["example.test", "www.example.test"]


def group_control(
        item_id="300",
        group_name="BridgeGroupTest"
):
    return {
        "name": "Block Test Group",
        "item_id": item_id,
        "enabled": True,
        "type": "toggle",
        "action": "pihole_group_toggle",
        "parameters": {
            "group_name": group_name
        }
    }


class TestBridgeFlow(unittest.IsolatedAsyncioTestCase):
    async def run_polls(
            self,
            fake_url,
            checkbox_states,
            dry_run=False,
            controls=None
    ):
        data = example_config()

        data["settings"]["dry_run"] = dry_run
        data["pihole"]["instances"][0]["url"] = fake_url

        if controls is not None:
            data["controls"] = controls

        sdk = AsyncMock()
        responses = []

        for state in checkbox_states:

            if isinstance(state, Exception):
                responses.append(state)

            elif state is None:
                responses.append(
                    SimpleNamespace(items=[])
                )

            elif isinstance(state, dict):
                responses.append(
                    SimpleNamespace(items=[
                        SimpleNamespace(
                            id=item_id,
                            completed=completed
                        )
                        for item_id, completed in state.items()
                    ])
                )

            else:
                responses.append(
                    SimpleNamespace(items=[
                        SimpleNamespace(
                            id="300",
                            completed=state
                        )
                    ])
                )

        sdk.get_list.side_effect = responses

        client = SkylightClient(sdk, "100", "200")

        handlers = {
            "pihole_domain_block": PiHoleAction(
                data["pihole"],
                {"primary": "fake-password"}
            ),
            "pihole_group_toggle": PiHoleGroupAction(
                data["pihole"],
                {"primary": "fake-password"}
            )
        }

        position = 0

        async def finite_sleep(_seconds):
            nonlocal position
            position += 1

            if position >= len(checkbox_states):
                raise asyncio.CancelledError()

        with patch.dict(os.environ, {
            "NO_PROXY": "127.0.0.1,localhost",
            "no_proxy": "127.0.0.1,localhost"
        }):
            with patch(
                    "main.asyncio.sleep",
                    side_effect=finite_sleep
            ):
                with self.assertRaises(asyncio.CancelledError):
                    await main.monitor(
                        client, data, handlers
                    )

        self.assertEqual(
            sdk.get_list.await_count,
            len(checkbox_states)
        )

    async def test_block_unblock_and_unchanged_state(self):
        with fake_pihole(DOMAINS) as (fake, url):
            await self.run_polls(url, [False, True, True, False])

            self.assertEqual(fake.writes, [
                (domain, enabled)
                for enabled in (True, False)
                for domain in DOMAINS
            ])
            self.assertEqual(fake.auth_attempts, 3)
            self.assertEqual(fake.logout_count, 3)
            for rule in fake.rules.values():
                self.assertFalse(rule["enabled"])
                self.assertEqual(rule["comment"], "Keep this comment")
                self.assertEqual(rule["groups"], [0, 2])

    async def test_dry_run_does_not_write_rules(self):
        with fake_pihole(DOMAINS) as (fake, url):
            await self.run_polls(url, [True, False], dry_run=True)
            self.assertEqual(fake.writes, [])
            self.assertEqual(fake.auth_attempts, 2)
            self.assertTrue(all(not rule["enabled"] for rule in fake.rules.values()))

    async def test_retries_after_pihole_authentication_failure(self):
        with fake_pihole(DOMAINS, auth_failures=1) as (fake, url):
            await self.run_polls(url, [True, True])
            self.assertEqual(fake.auth_attempts, 2)
            self.assertEqual(fake.writes, [(domain, True) for domain in DOMAINS])
            self.assertTrue(all(rule["enabled"] for rule in fake.rules.values()))

    async def test_missing_item_does_not_change_pihole(self):
        with fake_pihole(DOMAINS) as (fake, url):
            await self.run_polls(url, [True, None])
            self.assertEqual(fake.auth_attempts, 1)
            self.assertTrue(all(rule["enabled"] for rule in fake.rules.values()))

    async def test_skylight_poll_failure_retains_applied_state(self):
        with fake_pihole(DOMAINS) as (fake, url):
            await self.run_polls(url, [True, OSError("simulated outage")])
            self.assertEqual(fake.auth_attempts, 1)
            self.assertTrue(all(rule["enabled"] for rule in fake.rules.values()))

    async def test_group_block_unblock_and_unchanged_state(self):
        with fake_pihole(DOMAINS) as (fake, url):

            original_rules = deepcopy(fake.rules)
            original_groups = deepcopy(fake.groups)

            await self.run_polls(
                url,
                [False, True, True, False],
                controls=[group_control()]
            )

            self.assertEqual(fake.group_writes, [
                ("BridgeGroupTest", True),
                ("BridgeGroupTest", False)
            ])

            self.assertEqual(fake.auth_attempts, 3)
            self.assertEqual(fake.logout_count, 3)

            self.assertEqual(fake.rules, original_rules)
            self.assertEqual(fake.groups, original_groups)

    async def test_group_dry_run(self):
        with fake_pihole(DOMAINS) as (fake, url):

            await self.run_polls(
                url,
                [True, False],
                dry_run=True,
                controls=[group_control()]
            )

            self.assertEqual(fake.group_writes, [])

            self.assertEqual(fake.group_reads, [
                "BridgeGroupTest",
                "BridgeGroupTest"
            ])

            self.assertEqual(fake.auth_attempts, 2)
            self.assertEqual(fake.logout_count, 2)

            self.assertFalse(
                fake.groups["BridgeGroupTest"]["enabled"]
            )

    async def test_group_retries_after_authentication_failure(self):
        with fake_pihole(
            DOMAINS, auth_failures=1
        ) as (fake, url):

            await self.run_polls(
                url,
                [True, True],
                controls=[group_control()]
            )

            self.assertEqual(fake.auth_attempts, 2)
            self.assertEqual(fake.logout_count, 1)

            self.assertEqual(fake.group_writes, [
                ("BridgeGroupTest", True)
            ])

            self.assertTrue(
                fake.groups["BridgeGroupTest"]["enabled"]
            )

    async def test_missing_group_retries_without_changes(self):
        with fake_pihole(DOMAINS) as (fake, url):

            original_groups = deepcopy(fake.groups)

            await self.run_polls(
                url,
                [True, True],
                controls=[
                    group_control(group_name="MissingGroup")
                ]
            )

            self.assertEqual(fake.auth_attempts, 2)
            self.assertEqual(fake.logout_count, 2)

            self.assertEqual(fake.group_reads, [
                "MissingGroup",
                "MissingGroup"
            ])

            self.assertEqual(fake.group_writes, [])
            self.assertEqual(fake.groups, original_groups)

    async def test_group_missing_item_retains_state(self):
        with fake_pihole(DOMAINS) as (fake, url):

            await self.run_polls(
                url,
                [True, None],
                controls=[group_control()]
            )

            self.assertEqual(fake.auth_attempts, 1)

            self.assertTrue(
                fake.groups["BridgeGroupTest"]["enabled"]
            )

            self.assertEqual(fake.group_writes, [
                ("BridgeGroupTest", True)
            ])

    async def test_group_poll_failure_retains_state(self):
        with fake_pihole(DOMAINS) as (fake, url):

            await self.run_polls(
                url,
                [True, OSError("simulated outage")],
                controls=[group_control()]
            )

            self.assertEqual(fake.auth_attempts, 1)

            self.assertTrue(
                fake.groups["BridgeGroupTest"]["enabled"]
            )

    async def test_mixed_domain_and_group_actions(self):
        with fake_pihole(DOMAINS) as (fake, url):

            controls = example_config()["controls"]
            controls.append(group_control(item_id="301"))

            await self.run_polls(
                url,
                [
                    {"300": False, "301": False},
                    {"300": True,  "301": False},
                    {"300": True,  "301": True},
                    {"300": False, "301": True},
                    {"300": False, "301": False}
                ],
                controls=controls
            )

            self.assertEqual(fake.writes, [
                (domain, enabled)
                for enabled in (True, False)
                for domain in DOMAINS
            ])

            self.assertEqual(fake.group_writes, [
                ("BridgeGroupTest", True),
                ("BridgeGroupTest", False)
            ])

            self.assertEqual(fake.auth_attempts, 6)
            self.assertEqual(fake.logout_count, 6)

            self.assertFalse(
                fake.groups["BridgeGroupTest"]["enabled"]
            )

            self.assertTrue(
                fake.groups["Default"]["enabled"]
            )

            self.assertTrue(
                fake.groups["OtherGroup"]["enabled"]
            )
