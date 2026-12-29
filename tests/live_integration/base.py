import os
import unittest

from tests.live_integration.fixtures import (
    PIHOLE_URL,
    REQUEST_TIMEOUT,
    authenticated_session,
    api_request,
    provision_fixtures
)


@unittest.skipUnless(
    os.environ.get("PIHOLE_LIVE_TESTS") == "1",
    "Live Pi-hole integration tests are disabled"
)
class LivePiHoleTestCase(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls.addClassCleanup(provision_fixtures)

    def setUp(self):

        # Restore a predictable starting state before each test.
        self.fixture = provision_fixtures()

        self.pihole_config = {
            "request_timeout": REQUEST_TIMEOUT,
            "instances": [
                {
                    "name": "integration",
                    "url": PIHOLE_URL,
                    "enabled": True
                }
            ]
        }

        self.passwords = {
            "integration": os.environ["PIHOLE_TEST_PASSWORD"]
        }

    def get_snapshot(self):

        with authenticated_session() as session:

            groups = api_request(
                session, "GET", "groups"
            )["groups"]

            clients = api_request(
                session, "GET", "clients"
            )["clients"]

            domains = api_request(
                session, "GET", "domains"
            )["domains"]

        return {
            "groups": {
                group["name"]: {
                    "id": group["id"],
                    "enabled": group["enabled"],
                    "comment": group["comment"]
                }
                for group in groups
            },
            "clients": {
                client["client"]: {
                    "id": client["id"],
                    "groups": sorted(client["groups"]),
                    "comment": client["comment"]
                }
                for client in clients
            },
            "domains": {
                (
                    rule["type"],
                    rule["kind"],
                    rule["domain"]
                ): {
                    "id": rule["id"],
                    "enabled": rule["enabled"],
                    "comment": rule["comment"],
                    "groups": sorted(rule["groups"])
                }
                for rule in domains
            }
        }