import ipaddress
import os
import subprocess
import time
import uuid

from contextlib import contextmanager
from urllib.parse import quote

import requests


PIHOLE_URL = "http://127.0.0.1:18081"
DNS_HOST = "127.0.0.1"
DNS_PORT = 1053
REQUEST_TIMEOUT = 10

GROUP_NAME = "BridgeGroupTest"
GROUP_COMMENT = "Skylight Bridge integration test group"

EXACT_DOMAIN = "example.com"
REGEX_DOMAIN = r"(^|\.)example\.net$"
STANDALONE_DOMAIN = "example.org"


@contextmanager
def authenticated_session():

    if os.environ.get("PIHOLE_LIVE_TESTS") != "1":
        raise RuntimeError(
            "Live integration testing is not enabled"
        )

    password = os.environ["PIHOLE_TEST_PASSWORD"]

    with requests.Session() as session:

        session.trust_env = False

        response = session.post(
            f"{PIHOLE_URL}/api/auth",
            json={"password": password},
            timeout=REQUEST_TIMEOUT
        )

        response.raise_for_status()

        auth = response.json()["session"]

        if not auth["valid"] or not auth.get("sid"):
            raise RuntimeError("Authentication failed")

        session.headers.update({
            "X-FTL-SID": auth["sid"]
        })

        try:
            yield session

        finally:
            response = session.delete(
                f"{PIHOLE_URL}/api/auth",
                timeout=REQUEST_TIMEOUT
            )
            response.raise_for_status()


def api_request(session, method, path, payload=None):

    response = session.request(
        method,
        f"{PIHOLE_URL}/api/{path}",
        json=payload,
        timeout=REQUEST_TIMEOUT
    )

    response.raise_for_status()

    result = response.json()

    processed = result.get("processed") or {}

    if processed.get("errors"):
        raise RuntimeError(
            f"Pi-hole API errors: {processed['errors']}"
        )

    return result


def discover_client(session):

    probe = (
        f"bridge-fixture-{uuid.uuid4().hex[:12]}"
        ".example.com"
    )

    subprocess.run(
        [
            "dig",
            f"@{DNS_HOST}",
            "-p", str(DNS_PORT),
            probe,
            "A",
            "+time=3",
            "+tries=1"
        ],
        check=True,
        capture_output=True,
        text=True,
        timeout=10
    )

    deadline = time.monotonic() + 10

    while time.monotonic() < deadline:

        result = api_request(
            session,
            "GET",
            "queries"
        )

        for query in result["queries"]:

            if query["domain"].rstrip(".") == probe:
                client_ip = query["client"]["ip"]

                return str(
                    ipaddress.ip_address(client_ip)
                )

        time.sleep(0.5)

    raise RuntimeError(
        "Unable to identify integration test DNS client"
    )


def ensure_resource(
    session,
    endpoint,
    collection,
    identity,
    payload,
    put_fields=None
):

    def find_resource():

        result = api_request(
            session,
            "GET",
            endpoint
        )

        matches = [
            entry
            for entry in result[collection]
            if entry[identity] == payload[identity]
        ]

        if len(matches) > 1:
            raise RuntimeError(
                f"Duplicate resource: {payload[identity]}"
            )

        return matches[0] if matches else None

    existing = find_resource()

    if existing is None:

        api_request(
            session,
            "POST",
            endpoint,
            payload
        )

        print(f"Created: {payload[identity]}")

    elif any(
        existing.get(key) != value
        for key, value in payload.items()
    ):

        encoded = quote(
            payload[identity],
            safe=""
        )

        api_request(
            session,
            "PUT",
            f"{endpoint}/{encoded}",
            payload | (put_fields or {})
        )

        print(f"Reset: {payload[identity]}")

    else:
        print(f"Already configured: {payload[identity]}")

    verified = find_resource()

    if verified is None or any(
        verified.get(key) != value
        for key, value in payload.items()
    ):
        raise RuntimeError(
            f"Verification failed: {payload[identity]}"
        )

    return verified


def provision_fixtures():

    with authenticated_session() as session:

        groups = api_request(
            session,
            "GET",
            "groups"
        )["groups"]

        unexpected = [
            group["name"]
            for group in groups
            if group["name"] not in (
                "Default",
                GROUP_NAME
            )
        ]

        if unexpected:
            raise RuntimeError(
                f"Unexpected groups detected: {unexpected}"
            )

        if not any(
            group["name"] == "Default"
            and group["id"] == 0
            and group["enabled"] is True
            for group in groups
        ):
            raise RuntimeError(
                "Default group is missing or disabled"
            )

        client_ip = discover_client(session)

        print(f"Detected DNS client: {client_ip}")

        clients = api_request(
            session, "GET", "clients"
        )["clients"]

        if any(
            client["client"] != client_ip
            for client in clients
        ):
            raise RuntimeError(
                "Unexpected clients detected"
            )

        domains = api_request(
            session, "GET", "domains"
        )["domains"]

        expected_domains = {
            ("deny", "exact", EXACT_DOMAIN),
            ("deny", "regex", REGEX_DOMAIN),
            ("deny", "exact", STANDALONE_DOMAIN)
        }

        if any(
            (rule["type"], rule["kind"], rule["domain"])
            not in expected_domains
            for rule in domains
        ):
            raise RuntimeError(
                "Unexpected domain rules detected"
            )

        group = ensure_resource(
            session,
            "groups",
            "groups",
            "name",
            {
                "name": GROUP_NAME,
                "comment": GROUP_COMMENT,
                "enabled": False
            }
        )

        group_id = group["id"]

        if group_id <= 0:
            raise RuntimeError("Invalid test group ID")

        ensure_resource(
            session,
            "clients",
            "clients",
            "client",
            {
                "client": client_ip,
                "comment": "Integration test DNS client",
                "groups": [0, group_id]
            }
        )

        ensure_resource(
            session,
            "domains/deny/exact",
            "domains",
            "domain",
            {
                "domain": EXACT_DOMAIN,
                "comment": "Integration test exact deny rule",
                "enabled": True,
                "groups": [group_id]
            },
            put_fields={
                "type": "deny",
                "kind": "exact"
            }
        )

        ensure_resource(
            session,
            "domains/deny/regex",
            "domains",
            "domain",
            {
                "domain": REGEX_DOMAIN,
                "comment": "Integration test regex deny rule",
                "enabled": True,
                "groups": [group_id]
            },
            put_fields={
                "type": "deny",
                "kind": "regex"
            }
        )

        ensure_resource(
            session,
            "domains/deny/exact",
            "domains",
            "domain",
            {
                "domain": STANDALONE_DOMAIN,
                "comment": (
                    "Standalone domain toggle integration test"
                ),
                "enabled": False,
                "groups": [0]
            },
            put_fields={
                "type": "deny",
                "kind": "exact"
            }
        )

        print("PASS: Integration test fixtures ready")

        return {
            "group_name": GROUP_NAME,
            "group_id": group_id,
            "client_ip": client_ip
        }


if __name__ == "__main__":
    provision_fixtures()