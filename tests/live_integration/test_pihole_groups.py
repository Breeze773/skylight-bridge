from actions.pihole import PiHoleGroupAction

from tests.live_integration.base import LivePiHoleTestCase

from tests.live_integration.fixtures import (
    GROUP_NAME,
    GROUP_COMMENT,
    authenticated_session,
    api_request
)


class TestLivePiHoleGroupAction(LivePiHoleTestCase):

    def setUp(self):
        super().setUp()

        self.action = PiHoleGroupAction(
            self.pihole_config,
            self.passwords
        )

    def set_group_state(self, state):

        # Independently establish a starting state.
        with authenticated_session() as session:

            api_request(
                session,
                "PUT",
                f"groups/{GROUP_NAME}",
                {
                    "name": GROUP_NAME,
                    "comment": GROUP_COMMENT,
                    "enabled": state
                }
            )

    def test_enable_group(self):

        expected = self.get_snapshot()

        self.assertFalse(
            expected["groups"][GROUP_NAME]["enabled"]
        )

        self.assertTrue(
            self.action.execute(
                GROUP_NAME,
                True,
                dry_run=False
            )
        )

        expected["groups"][GROUP_NAME]["enabled"] = True

        self.assertEqual(
            expected,
            self.get_snapshot()
        )

    def test_disable_group(self):

        self.set_group_state(True)

        expected = self.get_snapshot()

        self.assertTrue(
            expected["groups"][GROUP_NAME]["enabled"]
        )

        self.assertTrue(
            self.action.execute(
                GROUP_NAME,
                False,
                dry_run=False
            )
        )

        expected["groups"][GROUP_NAME]["enabled"] = False

        self.assertEqual(
            expected,
            self.get_snapshot()
        )

    def test_dry_run_enable(self):

        expected = self.get_snapshot()

        self.assertTrue(
            self.action.execute(
                GROUP_NAME,
                True,
                dry_run=True
            )
        )

        self.assertEqual(
            expected,
            self.get_snapshot()
        )

    def test_dry_run_disable(self):

        self.set_group_state(True)

        expected = self.get_snapshot()

        self.assertTrue(
            self.action.execute(
                GROUP_NAME,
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
                GROUP_NAME,
                True,
                dry_run=False
            )
        )

        expected = self.get_snapshot()

        self.assertTrue(
            expected["groups"][GROUP_NAME]["enabled"]
        )

        self.assertTrue(
            self.action.execute(
                GROUP_NAME,
                True,
                dry_run=False
            )
        )

        self.assertEqual(
            expected,
            self.get_snapshot()
        )

    def test_missing_group_does_not_modify_configuration(self):

        expected = self.get_snapshot()

        self.assertFalse(
            self.action.execute(
                "NonExistentIntegrationTestGroup",
                True,
                dry_run=False
            )
        )

        self.assertEqual(
            expected,
            self.get_snapshot()
        )