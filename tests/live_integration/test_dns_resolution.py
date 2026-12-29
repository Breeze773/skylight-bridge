import subprocess
import time

from actions.pihole import PiHoleAction, PiHoleGroupAction

from tests.live_integration.base import LivePiHoleTestCase

from tests.live_integration.fixtures import (
    DNS_HOST,
    DNS_PORT,
    GROUP_NAME,
    EXACT_DOMAIN,
    STANDALONE_DOMAIN
)


GROUP_DOMAINS = [
    EXACT_DOMAIN,
    "example.net",
    "www.example.net"
]

DNS_TIMEOUT = 10


class TestLiveDNSResolution(LivePiHoleTestCase):

    def setUp(self):
        super().setUp()

        self.group_action = PiHoleGroupAction(
            self.pihole_config,
            self.passwords
        )

        self.domain_action = PiHoleAction(
            self.pihole_config,
            self.passwords
        )

    def query_dns(self, domain, tcp=False):

        command = [
            "dig",
            f"@{DNS_HOST}",
            "-p", str(DNS_PORT),
            domain,
            "A",
            "+time=2",
            "+tries=1",
            "+noall",
            "+comments",
            "+answer"
        ]

        if tcp:
            command.append("+tcp")

        result = subprocess.run(
            command,
            capture_output=True,
            text=True,
            timeout=5
        )

        addresses = []

        for line in result.stdout.splitlines():

            if line.startswith(";"):
                continue

            fields = line.split()

            if len(fields) >= 5 and fields[3] == "A":
                addresses.append(fields[4])

        successful = (
            result.returncode == 0
            and "status: NOERROR" in result.stdout
        )

        return successful, addresses, result.stdout

    def assert_dns_state(
        self,
        domain,
        blocked,
        tcp=False
    ):

        deadline = time.monotonic() + DNS_TIMEOUT
        last_output = ""

        while time.monotonic() < deadline:

            successful, addresses, last_output = (
                self.query_dns(domain, tcp=tcp)
            )

            if successful and addresses:

                if blocked:
                    matches = all(
                        address == "0.0.0.0"
                        for address in addresses
                    )
                else:
                    matches = all(
                        address != "0.0.0.0"
                        for address in addresses
                    )

                if matches:
                    return

            time.sleep(0.5)

        expected = "blocked" if blocked else "allowed"
        protocol = "TCP" if tcp else "UDP"

        self.fail(
            f"Expected {domain} to be {expected} "
            f"over {protocol}.\n"
            f"Last DNS response:\n{last_output}"
        )

    def assert_group_dns_state(self, blocked):

        for domain in GROUP_DOMAINS:
            self.assert_dns_state(domain, blocked)

    def test_group_block_and_unblock(self):

        # Initially all domains should resolve normally.
        self.assert_group_dns_state(blocked=False)
        self.assert_dns_state(
            STANDALONE_DOMAIN,
            blocked=False
        )

        # Enable group-based blocking.
        self.assertTrue(
            self.group_action.execute(
                GROUP_NAME,
                True,
                dry_run=False
            )
        )

        self.assert_group_dns_state(blocked=True)

        # Confirm the unrelated domain remains accessible.
        self.assert_dns_state(
            STANDALONE_DOMAIN,
            blocked=False
        )

        # Confirm TCP DNS blocking as well.
        self.assert_dns_state(
            EXACT_DOMAIN,
            blocked=True,
            tcp=True
        )

        # Disable the group.
        self.assertTrue(
            self.group_action.execute(
                GROUP_NAME,
                False,
                dry_run=False
            )
        )

        self.assert_group_dns_state(blocked=False)

        self.assert_dns_state(
            EXACT_DOMAIN,
            blocked=False,
            tcp=True
        )

    def test_domain_block_and_unblock(self):

        self.assert_dns_state(
            STANDALONE_DOMAIN,
            blocked=False
        )

        # Enable the individual deny rule.
        self.assertTrue(
            self.domain_action.execute(
                [STANDALONE_DOMAIN],
                True,
                dry_run=False
            )
        )

        self.assert_dns_state(
            STANDALONE_DOMAIN,
            blocked=True
        )

        # Group-controlled domains must remain accessible.
        self.assert_group_dns_state(blocked=False)

        # Disable the individual rule.
        self.assertTrue(
            self.domain_action.execute(
                [STANDALONE_DOMAIN],
                False,
                dry_run=False
            )
        )

        self.assert_dns_state(
            STANDALONE_DOMAIN,
            blocked=False
        )

    def test_group_dry_run(self):

        self.assert_group_dns_state(blocked=False)

        self.assertTrue(
            self.group_action.execute(
                GROUP_NAME,
                True,
                dry_run=True
            )
        )

        # Dry run must not block any group domains.
        self.assert_group_dns_state(blocked=False)

        self.assertTrue(
            self.group_action.execute(
                GROUP_NAME,
                True,
                dry_run=False
            )
        )

        self.assert_group_dns_state(blocked=True)

        self.assertTrue(
            self.group_action.execute(
                GROUP_NAME,
                False,
                dry_run=True
            )
        )

        # Dry-run disable must leave domains blocked.
        self.assert_group_dns_state(blocked=True)

    def test_domain_dry_run(self):

        self.assert_dns_state(
            STANDALONE_DOMAIN,
            blocked=False
        )

        self.assertTrue(
            self.domain_action.execute(
                [STANDALONE_DOMAIN],
                True,
                dry_run=True
            )
        )

        self.assert_dns_state(
            STANDALONE_DOMAIN,
            blocked=False
        )

        self.assertTrue(
            self.domain_action.execute(
                [STANDALONE_DOMAIN],
                True,
                dry_run=False
            )
        )

        self.assert_dns_state(
            STANDALONE_DOMAIN,
            blocked=True
        )

        self.assertTrue(
            self.domain_action.execute(
                [STANDALONE_DOMAIN],
                False,
                dry_run=True
            )
        )

        self.assert_dns_state(
            STANDALONE_DOMAIN,
            blocked=True
        )