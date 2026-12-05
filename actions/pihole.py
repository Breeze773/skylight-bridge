import logging
from urllib.parse import quote

import requests

logger = logging.getLogger(__name__)


class PiHoleAction:

    def __init__(self, config, passwords):
        self.instances = config["instances"]
        self.timeout = config["request_timeout"]
        self.passwords = passwords

    def get_rules(self, session, url):
        response = session.get(
            f"{url}/api/domains/deny/exact",
            timeout=self.timeout
        )
        response.raise_for_status()

        return {
            rule["domain"]: rule
            for rule in response.json()["domains"]
        }

    def update_instance(
        self, instance, domains, state, dry_run
    ):
        name = instance["name"]
        url = instance["url"].rstrip("/")

        with requests.Session() as session:

            response = session.post(
                f"{url}/api/auth",
                json={"password": self.passwords[name]},
                timeout=self.timeout
            )
            response.raise_for_status()

            auth = response.json()["session"]

            if not auth["valid"] or not auth.get("sid"):
                raise RuntimeError("Authentication failed")

            session.headers.update({
                "X-FTL-SID": auth["sid"]
            })

            try:
                rules = self.get_rules(session, url)

                missing = [
                    domain for domain in domains
                    if domain not in rules
                ]

                if missing:
                    raise RuntimeError(
                        f"Missing domain rules: {missing}"
                    )

                for domain in domains:
                    rule = rules[domain]

                    if rule["enabled"] == state:
                        logger.info(
                            "%s | %s | Already %s",
                            name, domain,
                            "enabled" if state else "disabled"
                        )
                        continue

                    payload = {
                        "type": "deny",
                        "kind": "exact",
                        "enabled": state,
                        "comment": rule["comment"],
                        "groups": rule["groups"]
                    }

                    if dry_run:
                        logger.info(
                            "DRY RUN | %s | %s | %s -> %s",
                            name, domain,
                            rule["enabled"], state
                        )
                        continue

                    encoded_domain = quote(domain, safe="")

                    response = session.put(
                        f"{url}/api/domains/deny/exact/"
                        f"{encoded_domain}",
                        json=payload,
                        timeout=self.timeout
                    )
                    response.raise_for_status()

                    processed = response.json().get(
                        "processed"
                    ) or {}

                    if processed.get("errors"):
                        raise RuntimeError(
                            f"Failed to update {domain}"
                        )

                    logger.info(
                        "%s | %s | Updated to %s",
                        name, domain, state
                    )

                # Verify actual state after live updates.
                if not dry_run:
                    verified = self.get_rules(session, url)

                    for domain in domains:
                        if (
                            domain not in verified
                            or verified[domain]["enabled"] != state
                        ):
                            raise RuntimeError(
                                f"Verification failed: {domain}"
                            )

            finally:
                try:
                    response = session.delete(
                        f"{url}/api/auth",
                        timeout=self.timeout
                    )
                    response.raise_for_status()

                except requests.RequestException:
                    logger.warning(
                        "%s | Session logout failed", name
                    )

    def execute(self, domains, state, dry_run=True):
        success = True
        enabled_count = 0

        if not isinstance(state, bool):
            raise ValueError("State must be a boolean")

        for instance in self.instances:

            if not instance["enabled"]:
                logger.debug(
                    "Skipping disabled instance: %s",
                    instance["name"]
                )
                continue

            enabled_count += 1

            try:
                self.update_instance(
                    instance,
                    domains,
                    state,
                    dry_run
                )

            except Exception as error:
                success = False

                logger.error(
                    "%s | Action failed: %s",
                    instance["name"],
                    error
                )

        return success and enabled_count > 0