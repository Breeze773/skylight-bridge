from actions.pihole import PiHoleAction

from tests.live_integration.base import LivePiHoleTestCase

from tests.live_integration.fixtures import (
    EXACT_DOMAIN,
    STANDALONE_DOMAIN,
    authenticated_session,
    api_request
)


class TestLivePiHoleDomainAction(LivePiHoleTestCase):

    def setUp(self):
        super().setUp()

        self.action = PiHoleAction(
            self.pihole_config,
            self.passwords
        )

        self.rule_key = (
            "deny",
            "exact",
            STANDALONE_DOMAIN
        )

    def set_domain_state(self, state):

        with authenticated_session() as session:

            api_request(
                session,
                "PUT",
                f"domains/deny/exact/{STANDALONE_DOMAIN}",
                {
                    "type": "deny",
                    "kind": "exact",
                    "enabled": state,
                    "comment": (
                        "Standalone domain toggle integration test"
                    ),
                    "groups": [0]
                }
            )

    def test_enable_domain(self):

        expected = self.get_snapshot()

        self.assertFalse(
            expected["domains"][self.rule_key]["enabled"]
        )

        self.assertTrue(
            self.action.execute(
                [STANDALONE_DOMAIN],
                True,
                dry_run=False
            )
        )

        expected["domains"][self.rule_key]["enabled"] = True

        self.assertEqual(
            expected,
            self.get_snapshot()
        )

    def test_disable_domain(self):

        self.set_domain_state(True)

        expected = self.get_snapshot()

        self.assertTrue(
            expected["domains"][self.rule_key]["enabled"]
        )

        self.assertTrue(
            self.action.execute(
                [STANDALONE_DOMAIN],
                False,
                dry_run=False
            )
        )

        expected["domains"][self.rule_key]["enabled"] = False

        self.assertEqual(
            expected,
            self.get_snapshot()
        )

    def test_dry_run_enable(self):

        expected = self.get_snapshot()

        self.assertTrue(
            self.action.execute(
                [STANDALONE_DOMAIN],
                True,
                dry_run=True
            )
        )

        self.assertEqual(
            expected,
            self.get_snapshot()
        )

    def test_dry_run_disable(self):

        self.set_domain_state(True)

        expected = self.get_snapshot()

        self.assertTrue(
            self.action.execute(
                [STANDALONE_DOMAIN],
                False,
                dry_run=True
            )
        )

        self.assertEqual(
            expected,
            self.get_snapshot()
        )

    def test_repeated_execution(self):

        self.assertTrue(
            self.action.execute(
                [STANDALONE_DOMAIN],
                True,
                dry_run=False
            )
        )

        expected = self.get_snapshot()

        self.assertTrue(
            expected["domains"][self.rule_key]["enabled"]
        )

        self.assertTrue(
            self.action.execute(
                [STANDALONE_DOMAIN],
                True,
                dry_run=False
            )
        )

        self.assertEqual(
            expected,
            self.get_snapshot()
        )

    def test_missing_domain_prevents_partial_update(self):

        expected = self.get_snapshot()

        self.assertFalse(
            self.action.execute(
                [
                    STANDALONE_DOMAIN,
                    "nonexistent.example.invalid"
                ],
                True,
                dry_run=False
            )
        )

        self.assertEqual(
            expected,
            self.get_snapshot()
        )

    def test_multiple_domains(self):

        domains = [
            EXACT_DOMAIN,
            STANDALONE_DOMAIN
        ]

        expected = self.get_snapshot()

        self.assertTrue(
            self.action.execute(
                domains,
                False,
                dry_run=False
            )
        )

        for domain in domains:
            key = ("deny", "exact", domain)
            expected["domains"][key]["enabled"] = False

        self.assertEqual(
            expected,
            self.get_snapshot()
        )

        self.assertTrue(
            self.action.execute(
                domains,
                True,
                dry_run=False
            )
        )

        for domain in domains:
            key = ("deny", "exact", domain)
            expected["domains"][key]["enabled"] = True

        self.assertEqual(
            expected,
            self.get_snapshot()
        )