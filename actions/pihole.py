import logging
from contextlib import contextmanager
from urllib.parse import quote

import requests

from config import validate_group_name

logger = logging.getLogger(__name__)


class _PiHoleBaseAction:

    def __init__(self, config, passwords):
        self.instances = config["instances"]
        self.timeout = config["request_timeout"]
        self.passwords = passwords

    @contextmanager
    def authenticated_session(self, instance):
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
                yield session, url

            finally:
                try:
                    response = session.delete(
                        f"{url}/api/auth",
                        timeout=self.timeout
                    )
                    response.raise_for_status()

                except requests.RequestException:
                    logger.warning(
                        "%s | Session logout failed",
                        name
                    )

    def _execute(self, target, state, dry_run):

        if not isinstance(state, bool):
            raise ValueError("State must be a boolean")

        success = True
        enabled_count = 0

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
                    target,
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


class PiHoleAction(_PiHoleBaseAction):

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

        with self.authenticated_session(instance) as (session, url):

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
                        name,
                        domain,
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
                        name,
                        domain,
                        rule["enabled"],
                        state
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
                    name,
                    domain,
                    state
                )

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

    def execute(self, domains, state, dry_run=True):
        return self._execute(domains, state, dry_run)


class PiHoleGroupAction(_PiHoleBaseAction):

    def get_group(self, session, group_url, group_name):

        response = session.get(
            group_url,
            timeout=self.timeout
        )

        response.raise_for_status()

        groups = response.json()["groups"]

        if (
            len(groups) != 1
            or groups[0]["name"] != group_name
        ):
            raise RuntimeError(
                f"Expected exactly one matching group: "
                f"{group_name}"
            )

        group = groups[0]

        if type(group["id"]) is not int or group["id"] <= 0:
            raise RuntimeError(
                "Refusing to modify reserved or invalid group"
            )

        if not isinstance(group["enabled"], bool):
            raise RuntimeError(
                "Invalid group enabled state"
            )

        return group

    def update_instance(
        self, instance, group_name, state, dry_run
    ):
        validate_group_name(group_name)

        name = instance["name"]

        with self.authenticated_session(instance) as (session, url):

            encoded_name = quote(group_name, safe="")

            group_url = (
                f"{url}/api/groups/{encoded_name}"
            )

            group = self.get_group(
                session,
                group_url,
                group_name
            )

            if group["enabled"] == state:
                logger.info(
                    "%s | Group %s | Already %s",
                    name,
                    group_name,
                    "enabled" if state else "disabled"
                )
                return

            if dry_run:
                logger.info(
                    "DRY RUN | %s | Group %s | %s -> %s",
                    name,
                    group_name,
                    group["enabled"],
                    state
                )
                return

            payload = {
                "name": group["name"],
                "comment": group["comment"],
                "enabled": state
            }

            response = session.put(
                group_url,
                json=payload,
                timeout=self.timeout
            )

            response.raise_for_status()

            processed = response.json().get(
                "processed"
            ) or {}

            if processed.get("errors"):
                raise RuntimeError(
                    f"Failed to update group: {group_name}"
                )

            verified = self.get_group(
                session,
                group_url,
                group_name
            )

            if (
                verified["id"] != group["id"]
                or verified["enabled"] != state
                or verified["comment"] != group["comment"]
            ):
                raise RuntimeError(
                    f"Group verification failed: {group_name}"
                )

            logger.info(
                "%s | Group %s | Updated to %s",
                name,
                group_name,
                state
            )

    def execute(self, group_name, state, dry_run=True):
        validate_group_name(group_name)

        return self._execute(
            group_name,
            state,
            dry_run
        )