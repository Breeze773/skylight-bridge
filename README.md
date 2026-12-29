[![Pipeline to Test Code and Publish artifacts](https://github.com/Breeze773/skylight-bridge/actions/workflows/main-pipeline.yml/badge.svg)](https://github.com/Breeze773/skylight-bridge/actions/workflows/main-pipeline.yml)
# Skylight Bridge

A lightweight, configuration-driven Python service that turns a Skylight Calendar checklist into a home automation control panel.

Skylight Bridge polls the unofficial Skylight cloud API, reads the state of configured checklist items, and invokes actions against services on the local network. The integration supports **Pi-hole v6 domain-based and group-based blocking**, allowing a family member to enable or disable individual deny rules or entire groups of rules directly from a Skylight touchscreen. Group-based blocking is introduced in version 0.2.0; existing domain-based configurations remain compatible.

No modification to the Skylight hardware or firmware is required. The service is designed to run unattended in Docker Swarm, but can also be run interactively for local development.

> **Disclaimer:** This is an independent integration, not an official Skylight or Pi-hole product. It relies on an unofficial Skylight API that may change without notice. Use it with a Skylight account and network you are authorized to manage.

## Contents

- [Features](#features)
- [Supported actions](#supported-actions)
- [How it works](#how-it-works)
- [Prerequisites](#prerequisites)
- [Configure Skylight and Pi-hole](#configure-skylight-and-pi-hole)
- [Configuration reference](#configuration-reference)
- [Local development](#local-development)
- [Credential management](#credential-management)
- [Docker and Portainer deployment](#docker-and-portainer-deployment)
- [Testing and troubleshooting](#testing-and-troubleshooting)
- [Security and limitations](#security-and-limitations)
- [Project structure and roadmap](#project-structure-and-roadmap)

## Features

- Use persistent Skylight checklist items as on/off controls.
- Define multiple controls in `config.json` without hardcoding item IDs or domain names in Python.
- Enable or disable existing exact-match Pi-hole deny rules on one or more Pi-hole v6 instances.
- Enable or disable existing Pi-hole groups containing exact and/or regex deny rules, without listing every domain in the bridge configuration.
- Preserve rule comments and group assignments, and group names and comments.
- Protect the Pi-hole Default group from group-toggle actions.
- Skip disabled controls and disabled Pi-hole instances.
- Detect state changes, retry failed actions and periodically reconcile actual rule or group state with Skylight.
- Avoid unnecessary rule or group writes when the desired state is already applied.
- Support read-only dry runs before enabling live updates.
- Support interactive credentials during development and Docker Swarm secrets in production.
- Run as a non-root container with no published ports.
- Run automated unit and integration tests in GitHub Actions before building and publishing eligible images to GitHub Container Registry (GHCR).

## Supported actions

| Action | Description | Configuration parameter |
| --- | --- | --- |
| `pihole_domain_block` | Enable or disable individual existing exact deny rules. | `domains` (array of strings) |
| `pihole_group_toggle` | Enable or disable an existing Pi-hole group; its members are managed in Pi-hole. | `group_name` (string) |

Both action types can be used in the same configuration. Group-based blocking is useful when a service requires many domains or regular expressions because the rules can be maintained in Pi-hole rather than in the bridge's JSON configuration. Existing domain-based controls do not need to be migrated.

## How it works

```mermaid
flowchart TD
    A[Skylight Calendar: Home Controls] <--> B[Skylight Cloud API]
    B <--> C[Skylight Bridge: Python polling service]
    D[config.json] --> C
    E[Docker Swarm secrets] --> C
    C --> F[Domain action]
    C --> I[Group action]
    F --> G[Pi-hole primary]
    F --> H[Pi-hole secondary]
    I --> G
    I --> H
```

Create a list on Skylight called **Home Controls**, with items such as **Block YouTube** and **Block Roblox**. Each item acts as a persistent toggle:

| Checklist item | Desired state | Pi-hole action |
| --- | --- | --- |
| Checked (`completed = true`) | BLOCK | Enable the configured deny rules or group |
| Unchecked (`completed = false`) | ALLOW | Disable the configured deny rules or group |
| Item missing or invalid | Unknown | Skip the control; leave existing rule or group state unchanged |
| Skylight API unavailable | Unknown | Leave existing rule or group state unchanged and retry polling |

Skylight is the source of truth. On startup, the service reads the current checkbox state and reconciles Pi-hole, even if no recent checkbox change occurred. Subsequent actions run on state changes, failed-action retries, or the configured reconciliation interval.

If a Pi-hole instance fails, the action handler attempts the other enabled instances. A control is considered successfully applied only when all enabled instances succeed. Failed controls are retried on subsequent polling cycles; already-correct rules or groups are skipped.

This integration does **not** turn off Pi-hole's global ad-blocking functionality. It modifies only the configured domain rules or groups. The Default group is protected from group-toggle actions. There is no time-based schedule in this version.

## Prerequisites

- A Skylight Calendar and an account with access to its lists.
- One or more Pi-hole **v6** instances with REST API access.
- Python 3.14 for local development (initial development version: 3.14.0).
- Network access from the application to the Skylight cloud and each enabled Pi-hole API.
- Docker Engine in Swarm mode and optionally Portainer for production deployment.

The project uses the direct dependencies pinned in `requirements.txt`. The original pins are:

```text
pyskylight==0.6.0
requests==2.34.2
```

## Configure Skylight and Pi-hole

### 1. Prepare the Skylight list

1. Open **Lists** on the Skylight Calendar.
2. Create a list named `Home Controls` (an **Other** list is suitable).
3. Add a persistent item for each control, for example `Block YouTube` and `Block Roblox`.
4. Enable completed items in the list display filter so the item stays visible when checked. This preference may apply to all lists, rather than just the control list.
5. Verify that the item can be checked and unchecked repeatedly.

Discover the frame, list, and item IDs using the development test script or the read-only example below. The IDs, not the display names, identify the control. Renaming a list or item is expected to retain its ID; verify after renaming. Deleting and recreating an item or list requires updating the configuration with its new ID.

<details>
<summary>Read-only Python example: discover Skylight IDs</summary>

```python
import asyncio
from getpass import getpass

from pyskylight import PasswordAuth, Skylight


async def main():
    email = input("Skylight email: ")
    password = getpass("Skylight password: ")

    async with Skylight(PasswordAuth(email, password)) as skylight:
        for frame in await skylight.get_frames():
            print(f"Frame ID: {frame.id}")

            for entry in await skylight.get_lists(frame.id):
                print(f"List ID: {entry.id} | {entry.label}")
                control_list = await skylight.get_list(frame.id, entry.id)

                for item in control_list.items:
                    print(
                        f"  Item ID: {item.id} | {item.label} | "
                        f"Completed: {item.completed}"
                    )


if __name__ == "__main__":
    asyncio.run(main())
```

Save this locally as `discover_skylight.py`, then run `python discover_skylight.py` after installing dependencies. The script prompts for credentials and does not modify any data. Do not publish its output if it contains personal list names or account-specific IDs.

</details>

### 2. Prepare Pi-hole for domain-based blocking

For each enabled Pi-hole instance that will use `pihole_domain_block`:

1. Open the Pi-hole administration interface and navigate to **Domains**.
2. Create exact-match deny rules for the domains you want Skylight Bridge to manage, if they do not already exist.
3. Assign the rules to the appropriate Pi-hole client groups.
4. Leave the rules disabled initially if the Skylight checkbox is unchecked.
5. Obtain an API-capable credential. Prefer a Pi-hole application password where available; verify that it can read and update domain rules.

The service intentionally does not create missing rules or alter group memberships. If any required domain is missing from an instance, the action for that instance fails and is retried later.

### 3. Prepare Pi-hole for group-based blocking

For each enabled Pi-hole instance that will use `pihole_group_toggle`:

1. Navigate to **Group Management → Groups** and create a group, for example `Roblox`.
2. In **Clients**, assign the relevant devices or client subnets to both `Default` and the new group. Preserve other required memberships.
3. In **Domains**, create the appropriate exact or regex deny rules. For a regex, use the **RegEx filter** tab and **Add to denied domains**.
4. Assign these rules exclusively to the new group. Remove the rules' `Default` assignment so disabling the new group does not leave the same rules active through Default.
5. Leave the individual domain rules enabled. Disable the group initially if the Skylight checkbox is unchecked.
6. Toggle the group's status manually and use the Pi-hole Query Log to verify blocking and unblocking. Confirm that ordinary Default-group blocking still works.
7. Verify that the API credential can retrieve and update the group.

For a Roblox group, these are example regex deny rules to enter separately (without Markdown backticks):

```regex
(^|\.)roblox\.com$
(^|\.)rbxcdn\.com$
```

These match the base domains and their subdomains. They are starting examples, not a comprehensive Roblox blocking list. Use DNS query logs to identify additional service-specific domains and test with the actual client. Avoid blocking generic third-party infrastructure that unrelated services may also need.

The group must exist on every enabled Pi-hole instance, with the intended rule and client assignments. The bridge retrieves the group by its exact name, compares its current state with the desired state, updates it if necessary, and verifies the resulting state. It preserves the group identity, name and comment and does not create or delete groups, alter individual rules or manage client or domain memberships. The Default group (including group ID 0) cannot be toggled by the group action.

For a harmless pre-production test, create a separate group with an exact deny rule for `example.com` and a regex deny rule for `(^|\.)example\.net$`. Verify both resolve with the test group disabled, are blocked when enabled, and resolve again when disabled; use `example.org` as an unaffected comparison. Leave the test group disabled when finished.

### Docker Swarm ingress and client assignments

For multiple independent Pi-hole servers, use one distinct API endpoint per instance. If several node addresses route through Swarm ingress to the same single active Pi-hole replica, treat that as **one logical Pi-hole instance**, rather than configuring the same instance multiple times.

Swarm ingress may obscure individual client source IP addresses. Check the Pi-hole Query Log before choosing client assignments. For household-wide group blocking, if the ingress network is observed as the client source, add the verified ingress CIDR to **Clients** (for example, `10.0.0.0/24`) and assign it to Default and the desired blocking groups. This affects the clients represented by that subnet, not individual household devices. Clients seen outside the subnet require appropriate separate assignments.

Ingress routing can reach an active Pi-hole replica through a reachable Swarm node, but does not synchronize rule or group configuration between nodes, preserve node-local data during migration, or make an offline node's IP address reachable. Validate configuration persistence and DNS failover separately. If per-device blocking is required, consider a networking design that preserves individual client addresses.

## Configuration reference

Copy [`config.example.json`](config.example.json) to `config.json` and replace the illustrative IDs, network addresses and secret names with those for your installation. Start with `dry_run: true`.

### Complete example: mixed action types and two Pi-hole instances

The primary instance is enabled and the secondary is disabled in this example. Replace the placeholder IDs and addresses with values from your environment.

```json
{
  "skylight": {
    "frame_id": "[Your_Frame_ID]",
    "list_id": "[Your_List_ID]",
    "list_name": "Home Controls",
    "poll_interval": 30
  },
  "settings": {
    "dry_run": true,
    "log_level": "INFO",
    "reconciliation_interval": 300
  },
  "pihole": {
    "request_timeout": 10,
    "instances": [
      {
        "name": "pihole-primary",
        "url": "http://[PRIMARY-PI-HOLE-IP]:18080",
        "enabled": true,
        "password_secret": "pihole_primary_password"
      },
      {
        "name": "pihole-secondary",
        "url": "http://[SECONDARY-PI-HOLE-IP]:18080",
        "enabled": false,
        "password_secret": "pihole_secondary_password"
      }
    ]
  },
  "controls": [
    {
      "name": "Block YouTube",
      "item_id": "[YOUTUBE-ITEM-ID]",
      "enabled": true,
      "type": "toggle",
      "action": "pihole_domain_block",
      "parameters": {
        "domains": [
          "youtube.com",
          "www.youtube.com",
          "m.youtube.com",
          "youtu.be"
        ]
      }
    },
    {
      "name": "Block Roblox",
      "item_id": "[ROBLOX-ITEM-ID]",
      "enabled": true,
      "type": "toggle",
      "action": "pihole_group_toggle",
      "parameters": {
        "group_name": "Roblox"
      }
    }
  ]
}
```

### `skylight`

| Field | Type | Example | Description |
| --- | --- | --- | --- |
| `frame_id` | string | `"1234567"` | Unique ID of the Skylight frame. |
| `list_id` | string | `"2345678"` | Unique ID of the list containing the controls. |
| `list_name` | string | `"Home Controls"` | Human-readable name used in logs; not used for lookup. |
| `poll_interval` | number | `30` | Seconds to wait between polling cycles. Must be positive. Actual cycle length also includes request and processing time. |

The entire configured list is retrieved in one API request per polling cycle. All enabled controls are evaluated from that result. This version monitors one Skylight list per service instance.

### `settings`

| Field | Type | Example | Description |
| --- | --- | --- | --- |
| `dry_run` | boolean | `true` | Read real API state and report intended changes without writing domain rules or groups. Set to `false` to enable live actions. |
| `log_level` | string | `"INFO"` | Python logging level, such as `DEBUG`, `INFO`, `WARNING`, or `ERROR`. |
| `reconciliation_interval` | number | `300` | Seconds between successful periodic reconciliations for each control. Must be positive. |

Recommended starting values are a 30-second polling interval and a 300-second reconciliation interval. During testing, 10 and 30–60 seconds respectively can make results easier to observe. The unofficial Skylight API's rate limits are not confirmed; avoid unnecessarily aggressive polling.

Dry run still requires working credentials, API connectivity and existing target Pi-hole domain rules or groups. It tests the read and comparison paths, not the write permissions or successful application of live updates.

### `pihole`

| Field | Type | Example | Description |
| --- | --- | --- | --- |
| `request_timeout` | number | `10` | Timeout in seconds passed to each Pi-hole HTTP request. |
| `instances` | array | See example | List of Pi-hole instances to manage. |

Each entry in `instances` contains:

| Field | Type | Example | Description |
| --- | --- | --- | --- |
| `name` | string | `"pihole-primary"` | Unique human-readable instance name, used for logs and credential lookup. |
| `url` | string | `"http://192.168.1.10:18080"` | Base URL of the Pi-hole web/API endpoint. Do not include `/admin` or `/api`. Use trusted HTTPS when available. |
| `enabled` | boolean | `true` | Whether to contact this instance. Disabled instances are skipped, including credential retrieval. |
| `password_secret` | string | `"pihole_primary_password"` | Name of the Docker secret file containing the Pi-hole credential, not the password itself. |

Use a unique instance name and a matching secret reference for each server. At least one Pi-hole instance must be enabled for a Pi-hole action to report success.

### `controls`

Each entry maps a single Skylight checklist item to an action.

| Field | Type | Example | Description |
| --- | --- | --- | --- |
| `name` | string | `"Block YouTube"` | Human-readable label used in logs. |
| `item_id` | string | `"345678901"` | Unique Skylight checklist item ID. Do not reuse an item ID in the configuration. |
| `enabled` | boolean | `true` | Whether the control is evaluated. Disabling a control leaves the current downstream state unchanged. |
| `type` | string | `"toggle"` | Persistent checked/unchecked state. Only `toggle` is currently supported. |
| `action` | string | `"pihole_group_toggle"` | Action handler: `pihole_domain_block` or `pihole_group_toggle`. |
| `parameters` | object | See below | Action-specific configuration. |

#### Action: `pihole_domain_block`

```json
"parameters": {
  "domains": [
    "youtube.com",
    "www.youtube.com",
    "m.youtube.com",
    "youtu.be"
  ]
}
```

`domains` is an array of exact domain names to manage on **every enabled Pi-hole instance**. Do not include URL schemes, paths or wildcard expressions. The domain action supports exact deny rules only. For regex rules, use a Pi-hole group and the group action. Per-control Pi-hole instance targeting is not supported.

A checked item enables these rules. An unchecked item disables them. Disabling a deny rule does not override other independent Pi-hole blocklists or allow/deny rules.

#### Action: `pihole_group_toggle`

Introduced in version 0.2.0.

```json
{
  "name": "Block Roblox",
  "item_id": "345678902",
  "enabled": true,
  "type": "toggle",
  "action": "pihole_group_toggle",
  "parameters": {
    "group_name": "Roblox"
  }
}
```

| Parameter | Type | Required | Description |
| --- | --- | --- | --- |
| `group_name` | string | Yes | Exact name of an existing Pi-hole group on every enabled instance. |

The group name must be a non-empty string. Names containing spaces are supported, but a name matching `Default` regardless of case or surrounding whitespace is rejected. The handler also rejects group ID 0.

A checked item enables the group; an unchecked item disables it. The individual domain rules remain enabled and their group assignments are maintained in Pi-hole. Other applicable Pi-hole rules and groups may still block a domain when the configured group is disabled.

The group action supports dry runs, idempotent updates, metadata preservation, live-state verification, multiple enabled Pi-hole instances, failure retries and scheduled reconciliation. A missing group is treated as an action failure rather than created automatically.

Do not assign the same group to multiple enabled controls. Avoid overlapping direct domain controls with group-controlled rules, since conflicting checkbox states can cause unexpected behavior.

### Example: add a second control

Add another item to the same Skylight list, obtain its item ID, and prepare the corresponding Pi-hole rules or group first. The example below shows two domain-based controls; the complete example above shows how to mix domain and group actions.

```json
[
  {
    "name": "Block YouTube",
    "item_id": "345678901",
    "enabled": true,
    "type": "toggle",
    "action": "pihole_domain_block",
    "parameters": {
      "domains": ["youtube.com", "www.youtube.com", "m.youtube.com", "youtu.be"]
    }
  },
  {
    "name": "Block TikTok",
    "item_id": "345678902",
    "enabled": true,
    "type": "toggle",
    "action": "pihole_domain_block",
    "parameters": {
      "domains": ["tiktok.com", "www.tiktok.com"]
    }
  }
]
```

The second item ID and domains are illustrative. These example domain sets are not exhaustive service-blocking lists. Avoid configuring the same domain in multiple enabled controls: conflicting checkbox states would cause the controls to compete for the same rule during reconciliation.

### Example: temporarily disable a Pi-hole instance

Set its `enabled` field to `false`:

```json
{
  "name": "pihole-secondary",
  "url": "http://192.168.1.11:18080",
  "enabled": false,
  "password_secret": "pihole_secondary_password"
}
```

Standard JSON does not support comments. Use `enabled` rather than commenting out an instance or control. When the server returns, update its URL if necessary, change `enabled` to `true`, ensure its secret is mounted, and restart or redeploy the application. Configuration is loaded at startup; it is not hot-reloaded.

### Example: enable production mode

After successfully testing the integration in dry-run mode, change the `settings` object to:

```json
{
  "dry_run": false,
  "log_level": "INFO",
  "reconciliation_interval": 300
}
```

In Swarm, create a new versioned config object and update the stack to reference it. An image rebuild is not required for configuration-only changes if the running image already supports the selected action types. Group actions require version 0.2.0 or later.

## Local development

From the repository root, create and activate a virtual environment:

**Windows PowerShell**

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
Copy-Item config.example.json config.json
python -m pip install -r requirements.txt
python -m pip check
```

**Linux / macOS**

```bash
python3 -m venv .venv
source .venv/bin/activate
cp config.example.json config.json
python -m pip install -r requirements.txt
python -m pip check
```

Edit `config.json` for your environment. Validate the JSON syntax if needed:

```bash
python -m json.tool config.json
```

Ensure `CREDENTIAL_MODE` is unset (or set to `interactive`), keep `dry_run` enabled, and run:

```bash
python main.py
```

The application prompts for the Skylight email, Skylight password and credentials for each enabled Pi-hole instance, unless matching secret files are already available. Stop the process with `Ctrl+C`.

## Credential management

Credentials should never be stored in `config.json`, committed to Git or copied into a Docker image. The `credentials.py` module loads credentials from files in `/run/secrets` when present, or uses interactive prompts for local development.

| Credential | Example secret name | Container file |
| --- | --- | --- |
| Skylight email | `skylight_email` | `/run/secrets/skylight_email` |
| Skylight password | `skylight_password` | `/run/secrets/skylight_password` |
| Primary Pi-hole password | `pihole_primary_password` | `/run/secrets/pihole_primary_password` |
| Secondary Pi-hole password | `pihole_secondary_password` | `/run/secrets/pihole_secondary_password` |

Skylight secret names are fixed by the current `main.py`. Pi-hole secret names come from each instance's `password_secret` setting. The corresponding mounted secret filename must match exactly.

Set `CREDENTIAL_MODE=secrets` in production. If a required secret is missing, the application fails at startup rather than waiting for an interactive prompt.

Keep the actual `config.json`, local secret files and development environment out of version control. A recommended `.gitignore` includes:

```gitignore
.venv/
venv/
__pycache__/
*.pyc
.idea/
.env
.env.*
secrets/
*.secret
*.pem
*.key
credentials.json
config.json
*.log
```

Commit the sanitized `config.example.json` instead. If a secret has ever been committed, removing it from the current tree is insufficient; rotate it and address the repository history.

## Docker and Portainer deployment

The Docker image contains application code and dependencies only. Swarm configs and secrets are mounted at runtime. The application runs under UID/GID `10001` and requires no published ports.

### 1. Obtain the image

GitHub Actions publishes eligible builds to GitHub Container Registry (GHCR). Once the 0.2.0 release image has been published, pull the pinned version on your Docker host:

```bash
docker pull ghcr.io/breeze773/skylight-bridge:0.2.0
```

Check the repository's GitHub Packages page for available tags before deployment; do not assume an unreleased version is available. For a private package, authenticate with GHCR and ensure Swarm has permission to pull the image.

Alternatively, build the image locally on a Docker host with the desired project source checked out:

```bash
docker build --pull -t skylight-bridge:0.2.0 .
```

Smoke tests for the locally built image (substitute the full GHCR image reference when testing the published image):

```bash
docker run --rm skylight-bridge:0.2.0 python --version
docker run --rm skylight-bridge:0.2.0 python -m pip check
docker run --rm skylight-bridge:0.2.0 id
docker run --rm skylight-bridge:0.2.0 python -c "from pathlib import Path; assert not Path('/app/config.json').exists(); assert not Path('/run/secrets/skylight_password').exists(); print('PASS')"
```

The expected UID/GID is `10001`. A pip cache permission warning on the non-root image is harmless if the dependency check reports no broken requirements. A build warning about `CREDENTIAL_MODE` is also harmless when its value is just `secrets`, not a credential.

### 2. Create Swarm configs and secrets

In Portainer, select the Swarm environment and open **Configs → Add config**. Create `skylight_bridge_config_v1` using the complete customized `config.json` with dry-run mode enabled.

Under **Secrets → Add secret**, create `skylight_email`, `skylight_password`, and the secret for each enabled Pi-hole instance. Use the actual secret values in Portainer, not in the stack YAML. The disabled secondary server does not require a secret yet.

### 3. Deploy the stack

Create a Portainer stack named `skylight-bridge` using the following example once the 0.2.0 image is available on GHCR. Adapt config and secret names to your installation. Replace `YOUR_SWARM_NODE` with an eligible node hostname (check `docker node ls` on a manager), or remove the placement constraint if all eligible nodes can reach Skylight, Pi-hole and the registry. For a local-only build, use the local image tag and retain placement on the node where it exists.

```yaml
version: "3.8"

services:
  bridge:
    image: ghcr.io/breeze773/skylight-bridge:0.2.0
    environment:
      CREDENTIAL_MODE: secrets
      TZ: America/Chicago
    configs:
      - source: skylight_bridge_config_v1
        target: /app/config.json
        uid: "10001"
        gid: "10001"
        mode: 0440
    secrets:
      - source: skylight_email
        target: skylight_email
        uid: "10001"
        gid: "10001"
        mode: 0400
      - source: skylight_password
        target: skylight_password
        uid: "10001"
        gid: "10001"
        mode: 0400
      - source: pihole_primary_password
        target: pihole_primary_password
        uid: "10001"
        gid: "10001"
        mode: 0400
    deploy:
      mode: replicated
      replicas: 1
      placement:
        constraints:
          - node.hostname == YOUR_SWARM_NODE
      restart_policy:
        condition: any
        delay: 10s
      update_config:
        parallelism: 1
        order: stop-first
      rollback_config:
        parallelism: 1
        order: stop-first
      resources:
        limits:
          cpus: "0.50"
          memory: 256M
        reservations:
          memory: 64M
    logging:
      driver: json-file
      options:
        max-size: "10m"
        max-file: "3"

configs:
  skylight_bridge_config_v1:
    external: true

secrets:
  skylight_email:
    external: true
  skylight_password:
    external: true
  pihole_primary_password:
    external: true
```

Use one replica to prevent competing controllers. Stop any locally running bridge or older scheduler managing the same rules before deploying.

If using the CLI instead of Portainer, save the customized stack as `docker-compose.yml` and run on a Swarm manager:

```bash
docker stack deploy -c docker-compose.yml skylight-bridge
```

For a private registry image, log in to the registry and add `--with-registry-auth` to the deploy command. For a locally built image that is not published to a registry, use `--resolve-image never` instead and retain the node placement constraint. Building a local image on one Swarm node does not make it available on other nodes.

### 4. Validate and promote to live mode

Inspect service tasks and logs from the Swarm manager:

```bash
docker service ps skylight-bridge_bridge --no-trunc
docker service logs -f --tail 50 skylight-bridge_bridge
```

Confirm the service has one running replica, starts without credential prompts and successfully performs dry-run actions when the Skylight checkbox changes.

For live mode:

1. Set `settings.dry_run` to `false` in the local configuration.
2. Create a new Swarm config, for example `skylight_bridge_config_v2`, containing the complete updated JSON.
3. Update both the service config source and the top-level config declaration in the stack YAML to reference the new config.
4. Redeploy the stack. Keep the local image pull option disabled if the image is not in a registry.
5. Confirm live-mode startup logs and test block/unblock from Skylight.

Swarm configs are immutable; create a new version for each change. Keep the previous known-good config for rollback. The same approach works for changing intervals, adding controls or enabling another Pi-hole instance.

To enable the secondary instance, also create its password secret and add it to both the service `secrets` list (with UID/GID `10001`, mode `0400`, matching target filename) and the top-level external `secrets` declaration. The JSON example's secondary secret name is `pihole_secondary_password`.

### 5. Upgrade to group-based blocking

1. Prepare and validate the required Pi-hole groups and client memberships.
2. Create a new versioned Swarm config, such as `skylight_bridge_config_v3`, with the updated controls.
3. In the Portainer stack, update the image to the published version 0.2.0 (or a later compatible version). Update the config source in the service and the top-level external config declaration to the new config name, keeping the mount path and permissions.
4. Stop any local test bridge managing the same controls, then update the stack. Swarm replaces the task; a separate restart is unnecessary. Merely creating the config object or forcing a restart does **not** change the service's config reference.
5. Check the startup and action logs, verify group state and DNS behavior, and retain the previous image and config as a compatible rollback pair.

Version 0.1.x does not implement the new group action. Upgrade the image and the group-action configuration together; do not deploy a new group-action config with an old image.

## Testing and troubleshooting

### Automated testing

From the repository root with the application dependencies installed:

**Unit tests**

```bash
python -m unittest discover -s tests/unit -t . -v
```

**Integration tests**

```bash
python -m unittest discover -s tests/integration -t . -v
```

The unit suite covers configuration validation, credentials, Skylight item state handling, Pi-hole domain and group actions and action dispatch. The integration suite runs the real bridge monitor and HTTP action handlers against a mocked Skylight SDK and a loopback-only fake Pi-hole HTTP server. It covers block/unblock transitions, dry runs, unchanged state, missing items or groups, failure recovery, metadata preservation and mixed action types. No production API connections or credentials are required.

The v0.2.0 development acceptance baseline is 45 unit tests and 12 mocked integration tests. Manual diagnostics are kept separately in `tests/manual/`; live checks should be run intentionally with an isolated test configuration.

### Continuous integration

```mermaid
flowchart LR
    U[Unit tests] --> I[Integration tests]
    I --> B[Docker image build and validation]
    B --> P[GHCR publish on eligible builds]
```

GitHub Actions runs unit tests before integration tests. Image creation depends on both test suites succeeding. Publication is restricted to eligible builds (such as the main branch and version tags), according to the workflow configuration.

The mocked tests exercise the application's HTTP contract but do not prove compatibility with a real Pi-hole release. A dedicated real Pi-hole container integration suite is planned.

### Example logs

A dry-run block action might produce:

```text
INFO | Block YouTube | State transition: False -> True
INFO | DRY RUN | pihole-primary | youtube.com | False -> True
INFO | Block YouTube | Dry run successful | State: True
```

After enabling live mode, successful updates might produce:

```text
WARNING | LIVE MODE: Actions will modify external systems
INFO | Block YouTube | State transition: False -> True
INFO | pihole-primary | youtube.com | Updated to True
INFO | Block YouTube | Action successful | State: True
```

A successful group-based block action might produce:

```text
INFO | Block Roblox | State transition: False -> True
INFO | pihole-primary | Group Roblox | Updated to True
INFO | Block Roblox | Action successful | State: True
```

Examples are abbreviated; the domain handler processes all configured domains and the group handler changes the specified group's status. Successful unchanged polling cycles may produce no log entry.

### Validation checklist

- [ ] The Skylight item remains visible and can be checked and unchecked.
- [ ] Frame, list and item IDs match the configuration.
- [ ] Dry-run actions succeed against every enabled Pi-hole instance.
- [ ] Checking the item in live mode enables the expected deny rules or group.
- [ ] Unchecking the item disables those rules or group.
- [ ] Group actions leave the individual rules, group membership and unrelated groups unchanged.
- [ ] DNS queries to each enabled Pi-hole behave as expected.
- [ ] Manual changes to the managed rule or group status are corrected at the next reconciliation.
- [ ] An unreachable Pi-hole produces an error and retries without crashing the monitor.
- [ ] Container restarts authenticate without prompts and reconcile the current checkbox state.
- [ ] Normal Pi-hole ad blocking remains active.

A direct DNS query can help verify the rule behavior independently of browser caches (replace the example address with your Pi-hole DNS server):

```bash
nslookup youtube.com 192.168.1.10
```

For a Roblox group, also test the configured domains (using the appropriate Pi-hole DNS address):

```bash
nslookup roblox.com 192.168.1.10
nslookup rbxcdn.com 192.168.1.10
```

Use a known resolvable subdomain or the Pi-hole Query Log if a domain apex has no address record. A blocked response may be `0.0.0.0`, `NXDOMAIN` or another response depending on your Pi-hole blocking mode. Test an actual client and consider cached DNS or existing connections.

### Common issues

| Symptom | What to check |
| --- | --- |
| `Required Docker secret missing` | Confirm external secret exists, service mounts it with the expected target filename, and `CREDENTIAL_MODE` is set appropriately. |
| Permission denied reading config or secret | Verify mount ownership matches the container UID/GID `10001` and file permissions permit reads. |
| `Control missing or invalid` | Verify IDs; check that the item was not deleted or recreated and that its completion state is valid. |
| `Missing domain rules` | Create every configured exact deny rule on the affected instance, with the correct group assignments. |
| `Expected exactly one matching group` | Verify the exact group name and that it exists on every enabled instance. |
| Group updates but clients are not blocked | Check that clients belong to the group, domain rules are enabled and assigned correctly, and Pi-hole sees the expected client address. |
| `Unsupported action: pihole_group_toggle` | Verify the deployed image is version 0.2.0 or later and the action name is correct. |
| Pi-hole authentication failure | Check password, application-password permissions, base URL and API version. |
| HTTP connection refused or timeout | Check Pi-hole availability, port, network routing and firewall settings. The service retries failed actions. |
| Service task rejected / image not found | Check that the local image exists on the node selected by the placement constraint, or publish to an accessible registry. |
| Checkbox changes but no DNS rules change | Confirm `dry_run` is `false`; check instance and control `enabled` settings and the logs. |
| DNS rules or groups update but an app still loads | Check client DNS, Pi-hole groups, cached DNS, browser secure DNS, VPNs, existing connections and other required service domains. |
| Rules unexpectedly change back | Skylight is authoritative during reconciliation. Check for competing bridge processes, schedulers or overlapping domain/group controls. |

### Restart and rollback

Force a service restart to verify unattended startup and reconciliation:

```bash
docker service update --force skylight-bridge_bridge
```

To stop live changes, switch the stack back to its dry-run config and redeploy, or temporarily scale the service to zero:

```bash
docker service scale skylight-bridge_bridge=0
```

**Stopping the service, disabling a control or switching to dry-run does not undo existing Pi-hole rule or group changes.** After stopping live writes, manually restore the affected rules or groups to their desired state if needed. To resume a scaled-down service, scale it to one replica again or redeploy the intended stack. For a version rollback, restore a compatible image and config together. Rolling back the application does not automatically undo downstream Pi-hole state.

## Security and limitations

- Skylight authentication and polling use an unofficial cloud API; availability, API compatibility, rate limits and long-term authentication behavior are not guaranteed.
- The control is not instant: changes take effect after Skylight sync, the next poll and downstream processing.
- Anyone authorized to edit the control item on Skylight can change the desired network state. A checkbox is not a separate access-control mechanism.
- Docker secrets protect credential storage and mounting, but HTTP connections to Pi-hole still transmit authentication data without transport encryption. Prefer trusted HTTPS and keep the Pi-hole API on a trusted network. Do not disable TLS verification to work around certificate errors.
- DNS-based blocking is not comprehensive content filtering. Other DNS resolvers, secure DNS, VPNs, cached responses and additional service domains can affect enforcement. This is not a tamper-proof parental-control or security boundary.
- Direct domain actions manage exact-match deny rules. Group actions toggle existing groups that can contain exact or regex rules; the supplied examples are not exhaustive. Client group membership and other rules or groups affect enforcement.
- Swarm ingress can obscure client identity; group assignments must match addresses actually seen by Pi-hole.
- Configuration is read at startup. Disabled controls and instances are not automatically restored or cleaned up.
- Pi-hole updates are not atomic across domains, groups or servers. A partial failure may temporarily leave different rule or group states; retries and reconciliation aim to converge them.
- A registry image can be pulled by eligible Swarm nodes, subject to connectivity and registry permissions. Application mobility does not synchronize node-local Pi-hole configuration; validate DNS redundancy and state persistence separately.

## Project structure and roadmap

```text
skylight-bridge/
├── actions/
│   ├── __init__.py
│   └── pihole.py            # Shared Pi-hole logic, domain and group actions
├── main.py                  # Polling, action dispatch, retries, reconciliation
├── config.py                # Configuration loading and validation
├── credentials.py           # Docker secrets or interactive prompts
├── skylight_client.py       # Read Skylight list item states
├── config.example.json      # Sanitized example configuration
├── config.json              # Local configuration; not committed
├── requirements.txt
├── Dockerfile
├── .dockerignore
├── .gitignore
├── docker-compose.yml       # Swarm stack definition
├── .github/
│   └── workflows/          # GitHub Actions CI/CD
├── tests/
│   ├── unit/               # Unit tests
│   ├── integration/        # Mock Skylight and loopback Pi-hole API
│   └── manual/             # Interactive live checks
└── README.md
```

Keep interactive diagnostic scripts outside automated discovery, in `tests/manual/`, and do not publish production credentials, personal IDs or diagnostic output.

### Planned enhancements

- Real Pi-hole Docker container integration tests in GitHub Actions for API compatibility and DNS resolution behavior.
- Improved blocking responsiveness when clients cache DNS or maintain active connections.
- Pi-hole configuration synchronization and Swarm DNS failover validation.
- Optional device-specific blocking where client source IPs are preserved.
- Generic HTTP/REST action handler for other local services.
- Home Assistant and MQTT integrations.
- Optional one-shot command controls in addition to persistent toggles.
- Improved health reporting, retry behavior and configuration validation.
- Trusted HTTPS deployment guidance for local API traffic.

Persistent `toggle` controls with `pihole_domain_block` and `pihole_group_toggle` are implemented. The roadmap items are not part of this release.

## Related projects and documentation

- [Skylight](https://myskylight.com/)
- [pyskylight](https://github.com/dknowles2/pyskylight) — unofficial Skylight Python client
- [Pi-hole documentation](https://docs.pi-hole.net/)
- [Pi-hole group management](https://docs.pi-hole.net/group_management/)
- [Pi-hole API documentation](https://docs.pi-hole.net/api/)
- [Docker Swarm ingress routing mesh](https://docs.docker.com/engine/swarm/ingress/)
- [Docker Swarm secrets](https://docs.docker.com/engine/swarm/secrets/)
- [Docker Swarm configs](https://docs.docker.com/engine/swarm/configs/)
- [Portainer documentation](https://docs.portainer.io/)
