"""Synthetic settings; never load the user's production config for tests."""

def example_config():
    return {
        "skylight": {
            "frame_id": "100",
            "list_id": "200",
            "list_name": "Test Controls",
            "poll_interval": 10,
        },
        "settings": {
            "dry_run": True,
            "log_level": "INFO",
            "reconciliation_interval": 300,
        },
        "pihole": {
            "request_timeout": 2,
            "instances": [
                {
                    "name": "primary",
                    "url": "http://127.0.0.1:1",
                    "enabled": True,
                    "password_secret": "pihole_primary_password",
                },
                {
                    "name": "secondary",
                    "url": "http://127.0.0.1:1",
                    "enabled": False,
                    "password_secret": "pihole_secondary_password",
                },
            ],
        },
        "controls": [
            {
                "name": "Block Example",
                "item_id": "300",
                "enabled": True,
                "type": "toggle",
                "action": "pihole_domain_block",
                "parameters": {
                    "domains": ["example.test", "www.example.test"]
                },
            }
        ],
    }
