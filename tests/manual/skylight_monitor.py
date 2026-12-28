import asyncio
import logging
from getpass import getpass
from pyskylight import PasswordAuth, Skylight

FRAME_ID = "5483692"
LIST_ID = "8671214"
ITEM_ID = "297813641"

POLL_INTERVAL = 30

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s | %(levelname)s | %(message)s",
    datefmt="%Y-%m-%d %H:%M:%S"
)

logger = logging.getLogger("skylight-bridge")


async def get_block_state(skylight):
    control_list = await skylight.get_list(
        FRAME_ID, LIST_ID
    )

    for item in control_list.items:
        if str(item.id) == ITEM_ID:
            if not isinstance(item.completed, bool):
                raise ValueError("Invalid checkbox state")

            return item.completed

    raise RuntimeError(
        f"Control item {ITEM_ID} not found"
    )


async def monitor(skylight):
    previous_state = None

    while True:
        try:
            current_state = await get_block_state(skylight)

            if current_state != previous_state:

                action = "BLOCK" if current_state else "ALLOW"

                if previous_state is None:
                    logger.info(
                        "Initial state: %s", action
                    )
                else:
                    logger.info(
                        "State changed: %s", action
                    )

                # Future Pi-hole integration goes here.
                logger.info(
                    "DRY RUN: Would set YouTube to %s",
                    action
                )

                previous_state = current_state

            else:
                logger.info(
                    "No change: YouTube %s",
                    "BLOCK" if current_state else "ALLOW"
                )

        except Exception as error:
            logger.error(
                "Polling failed (%s). Retaining previous state.",
                type(error).__name__
            )

        await asyncio.sleep(POLL_INTERVAL)


async def main():
    email = input("Skylight email: ")
    password = getpass("Skylight password: ")

    async with Skylight(
        PasswordAuth(email, password)
    ) as skylight:

        logger.info("Starting Skylight monitor")
        logger.info("Polling interval: %s seconds", POLL_INTERVAL)

        await monitor(skylight)


if __name__ == "__main__":
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        logger.info("Monitor stopped")