"""Exercise the real monitor, Skylight adapter and Pi-hole HTTP action."""
import asyncio
import os
import unittest
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

import main
from actions.pihole import PiHoleAction
from skylight_client import SkylightClient
from tests.fixtures import example_config
from tests.integration.fake_pihole import fake_pihole


DOMAINS = ["example.test", "www.example.test"]


class TestBridgeFlow(unittest.IsolatedAsyncioTestCase):
    async def run_polls(self, fake_url, checkbox_states, dry_run=False):
        data = example_config()
        data["settings"]["dry_run"] = dry_run
        data["pihole"]["instances"][0]["url"] = fake_url

        sdk = AsyncMock()
        responses = []
        for state in checkbox_states:
            if isinstance(state, Exception):
                responses.append(state)
            elif state is None:
                responses.append(SimpleNamespace(items=[]))
            else:
                responses.append(SimpleNamespace(items=[
                    SimpleNamespace(id="300", completed=state),
                ]))
        sdk.get_list.side_effect = responses

        client = SkylightClient(sdk, "100", "200")
        handlers = {
            "pihole_domain_block": PiHoleAction(
                data["pihole"], {"primary": "fake-password"}
            )
        }

        position = 0

        async def finite_sleep(_seconds):
            nonlocal position
            position += 1
            if position >= len(checkbox_states):
                raise asyncio.CancelledError()

        # Use real action dispatch and real HTTP to a local fake server,
        # but stop the infinite poll loop after the requested test cycles.
        with patch.dict(os.environ, {"NO_PROXY": "127.0.0.1,localhost", "no_proxy": "127.0.0.1,localhost"}):
            with patch("main.asyncio.sleep", side_effect=finite_sleep):
                with self.assertRaises(asyncio.CancelledError):
                    await main.monitor(client, data, handlers)

        self.assertEqual(sdk.get_list.await_count, len(checkbox_states))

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
