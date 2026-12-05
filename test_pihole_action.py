import logging
from getpass import getpass

from config import load_config
from actions.pihole import PiHoleAction


logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s | %(levelname)s | %(message)s",
    datefmt="%Y-%m-%d %H:%M:%S"
)


def main():
    config = load_config()

    passwords = {}

    for instance in config["pihole"]["instances"]:
        if instance["enabled"]:
            name = instance["name"]

            passwords[name] = getpass(
                f"Password for {name}: "
            )

    action = PiHoleAction(
        config["pihole"],
        passwords
    )

    for control in config["controls"]:

        if not control["enabled"]:
            continue

        if control["action"] != "pihole_domain_block":
            continue

        domains = control["parameters"]["domains"]

        print("\n===== TEST BLOCK =====")

        result = action.execute(
            domains,
            state=True,
            dry_run=True
        )

        print(f"Result: {'PASS' if result else 'FAIL'}")

        print("\n===== TEST ALLOW =====")

        result = action.execute(
            domains,
            state=False,
            dry_run=True
        )

        print(f"Result: {'PASS' if result else 'FAIL'}")


if __name__ == "__main__":
    main()