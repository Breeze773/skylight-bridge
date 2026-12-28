
import asyncio
import logging
import time
# from getpass import getpass

from credentials import get_credential
from pyskylight import PasswordAuth, Skylight

from config import load_config
from skylight_client import SkylightClient
from actions.pihole import PiHoleAction, PiHoleGroupAction


logger = logging.getLogger("skylight-bridge")


async def execute_action(control, state, handlers, dry_run):
    action_name = control["action"]

    handler = handlers.get(action_name)

    parameter_names = {
        "pihole_domain_block": "domains",
        "pihole_group_toggle": "group_name"
    }

    parameter_name = parameter_names.get(action_name)

    if handler is None or parameter_name is None:
        raise ValueError(
            f"Unsupported action: {action_name}"
        )

    target = control["parameters"][parameter_name]

    return await asyncio.to_thread(
        handler.execute,
        target,
        state,
        dry_run=dry_run
    )

async def monitor(client, config, handlers):
    previous_states = {}
    last_success = {}

    poll_interval = config["skylight"]["poll_interval"]
    reconciliation_interval = config["settings"][
        "reconciliation_interval"
    ]
    dry_run = config["settings"]["dry_run"]

    controls = [
        control for control in config["controls"]
        if control["enabled"]
    ]

    while True:

        # Retrieve all Skylight states in one request.
        try:
            states = await client.get_control_states()

        except Exception as error:
            logger.error(
                "Skylight polling failed (%s). "
                "Retaining existing state.",
                type(error).__name__
            )

            await asyncio.sleep(poll_interval)
            continue

        for control in controls:
            item_id = str(control["item_id"])
            name = control["name"]

            if item_id not in states:
                logger.warning(
                    "Control missing or invalid: %s (%s)",
                    name,
                    item_id
                )
                continue

            current_state = states[item_id]
            previous_state = previous_states.get(item_id)

            state_changed = current_state != previous_state

            reconciliation_due = (
                time.monotonic()
                - last_success.get(item_id, 0)
                >= reconciliation_interval
            )

            if not state_changed and not reconciliation_due:
                continue

            if state_changed:
                logger.info(
                    "%s | State transition: %s -> %s",
                    name,
                    previous_state,
                    current_state
                )
            else:
                logger.info(
                    "%s | Scheduled reconciliation",
                    name
                )

            try:
                success = await execute_action(
                    control,
                    current_state,
                    handlers,
                    dry_run
                )

                if success:
                    previous_states[item_id] = current_state
                    last_success[item_id] = time.monotonic()

                    logger.info(
                        "%s | %s successful | State: %s",
                        name,
                        "Dry run" if dry_run else "Action",
                        current_state
                    )

                else:
                    previous_states.pop(item_id, None)
                    last_success.pop(item_id, None)

                    logger.warning(
                        "%s | Action failed. Will retry.",
                        name
                    )

            except Exception as error:
                previous_states.pop(item_id, None)
                last_success.pop(item_id, None)

                logger.error(
                    "%s | Action error (%s). Will retry.",
                    name,
                    type(error).__name__
                )

        await asyncio.sleep(poll_interval)


async def main():
    config = load_config()

    logging.basicConfig(
        level=config["settings"]["log_level"],
        format="%(asctime)s | %(levelname)s | %(message)s",
        datefmt="%Y-%m-%d %H:%M:%S"
    )

    # Keep live actions disabled during integration testing.
    if config["settings"]["dry_run"]:
        logger.info("DRY RUN MODE: No changes will be made")
    else:
        logger.warning("LIVE MODE: Actions will modify external systems")

    if config["settings"]["reconciliation_interval"] <= 0:
        raise ValueError(
            "Reconciliation interval must be positive"
        )

    email = get_credential(
        "skylight_email",
        "Skylight email: ",
        hidden=False
    )

    password = get_credential(
        "skylight_password",
        "Skylight password: "
    )

    pihole_passwords = {}

    for instance in config["pihole"]["instances"]:
        if instance["enabled"]:
            name = instance["name"]

            pihole_passwords[name] = get_credential(
                instance["password_secret"],
                f"Pi-hole password for {name}: "
            )

    handlers = {
        "pihole_domain_block": PiHoleAction(
            config["pihole"],
            pihole_passwords
        ),
        "pihole_group_toggle": PiHoleGroupAction(
            config["pihole"],
            pihole_passwords
        )
    }

    async with Skylight(
        PasswordAuth(email, password)
    ) as skylight:

        client = SkylightClient(
            skylight,
            config["skylight"]["frame_id"],
            config["skylight"]["list_id"]
        )

        logger.info("Starting Skylight Bridge")
        logger.info(
            "Monitoring list: %s",
            config["skylight"]["list_name"]
        )
        logger.info(
            "Polling interval: %s seconds",
            config["skylight"]["poll_interval"]
        )
        logger.info(
            "Reconciliation interval: %s seconds",
            config["settings"]["reconciliation_interval"]
        )

        await monitor(client, config, handlers)


if __name__ == "__main__":
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        logger.info("Skylight Bridge stopped")
