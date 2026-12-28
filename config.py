import json
from pathlib import Path

CONFIG_PATH = Path(__file__).resolve().parent / "config.json"


def load_config():
    with CONFIG_PATH.open(encoding="utf-8") as file:
        config = json.load(file)

    validate_config(config)

    return config


def validate_group_name(group_name):
    if not isinstance(group_name, str) or not group_name.strip():
        raise ValueError(
            "group_name must be a non-empty string"
        )

    if group_name.strip().casefold() == "default":
        raise ValueError(
            "The Default Pi-hole group cannot be toggled"
        )

def validate_config(config):
    skylight = config["skylight"]

    for field in ("frame_id", "list_id", "poll_interval"):
        if field not in skylight:
            raise ValueError(f"Missing Skylight setting: {field}")

    if skylight["poll_interval"] <= 0:
        raise ValueError("Poll interval must be positive")

    item_ids = set()

    for control in config["controls"]:
        for field in (
            "name",
            "item_id",
            "enabled",
            "type",
            "action"
        ):
            if field not in control:
                raise ValueError(
                    f"Missing control setting: {field}"
                )

        item_id = str(control["item_id"])

        if item_id in item_ids:
            raise ValueError(f"Duplicate item ID: {item_id}")

        item_ids.add(item_id)

        if control["type"] != "toggle":
            raise ValueError(
                f"Unsupported control type: {control['type']}"
            )
        if control["action"] == "pihole_group_toggle":
            parameters = control.get("parameters")

            if not isinstance(parameters, dict):
                raise ValueError(
                    "pihole_group_toggle requires parameters"
                )

            validate_group_name(
                parameters.get("group_name")
            )

    if not isinstance(config["settings"]["dry_run"], bool):
        raise ValueError("dry_run must be a boolean")