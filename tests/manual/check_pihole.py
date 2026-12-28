from getpass import getpass

import requests

from config import load_config


def test_instance(instance, domains, timeout):
    name = instance["name"]
    url = instance["url"].rstrip("/")

    print(f"\nTesting Pi-hole: {name}")
    print(f"URL: {url}")

    password = getpass(f"Password for {name}: ")

    with requests.Session() as session:

        response = session.post(
            f"{url}/api/auth",
            json={"password": password},
            timeout=timeout
        )

        response.raise_for_status()

        auth = response.json()["session"]

        if not auth["valid"] or not auth.get("sid"):
            raise RuntimeError("Authentication failed")

        session.headers.update({
            "X-FTL-SID": auth["sid"]
        })

        print("Authentication successful")

        try:
            response = session.get(
                f"{url}/api/domains/deny/exact",
                timeout=timeout
            )

            response.raise_for_status()

            rules = {
                rule["domain"]: rule
                for rule in response.json()["domains"]
            }

            for domain in domains:
                rule = rules.get(domain)

                if rule is None:
                    print(f"{domain:25} | MISSING")
                    continue

                print(
                    f"{domain:25} | "
                    f"Enabled: {rule['enabled']} | "
                    f"Groups: {rule.get('groups', [])}"
                )

        finally:
            try:
                session.delete(
                    f"{url}/api/auth",
                    timeout=timeout
                )
            except requests.RequestException:
                print("Warning: Session logout failed")


def main():
    config = load_config()

    pihole = config["pihole"]

    domains = sorted({
        domain
        for control in config["controls"]
        if control["enabled"]
        and control["action"] == "pihole_domain_block"
        for domain in control["parameters"]["domains"]
    })

    for instance in pihole["instances"]:

        if not instance["enabled"]:
            continue

        try:
            test_instance(
                instance,
                domains,
                pihole["request_timeout"]
            )

        except Exception as error:
            print(f"ERROR: {error}")


if __name__ == "__main__":
    main()