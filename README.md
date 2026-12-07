# Skylight Bridge

A lightweight, configuration-driven Python service that turns a Skylight Calendar checklist into a home automation control panel.

Skylight Bridge polls the unofficial Skylight cloud API, reads the state of configured checklist items, and invokes actions against services on the local network. The first supported integration is **Pi-hole v6 domain blocking**, allowing a family member to enable or disable selected website deny rules directly from a Skylight touchscreen.

No modification to the Skylight hardware or firmware is required. The service is designed to run unattended in Docker Swarm, but can also be run interactively for local development.

> **Disclaimer:** This is an independent integration, not an official Skylight or Pi-hole product. It relies on an unofficial Skylight API that may change without notice. Use it with a Skylight account and network you are authorized to manage.

## Contents

- [Features](#features)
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
- Preserve existing rule comments and group assignments.
- Skip disabled controls and disabled Pi-hole instances.
- Detect state changes, retry failed actions and periodically reconcile actual rule state with Skylight.
- Avoid unnecessary rule writes when the desired state is already applied.
- Support read-only dry runs before enabling live updates.
- Support interactive credentials during development and Docker Swarm secrets in production.
- Run as a non-root container with no published ports.

## How it works

```mermaid
flowchart TD
    A[Skylight Calendar: Home Controls] <--> B[Skylight Cloud API]
    B <--> C[Skylight Bridge: Python polling service]
    D[config.json] --> C
    E[Docker Swarm secrets] --> C
    C --> F[Pi-hole action handler]
    F --> G[Pi-hole primary]
    F --> H[Pi-hole secondary]
```

Create a list on Skylight called **Home Controls**, with an item named **Block YouTube**. The item acts as a persistent toggle:

| Checklist item | Desired state | Pi-hole action |
| --- | --- | --- |
| Checked (`completed = true`) | BLOCK | Enable the configured exact deny rules |
| Unchecked (`completed = false`) | ALLOW | Disable the configured exact deny rules |
| Item missing or invalid | Unknown | Skip the control; leave existing rules unchanged |
| Skylight API unavailable | Unknown | Leave existing rules unchanged and retry polling |

Skylight is the source of truth. On startup, the service reads the current checkbox state and reconciles Pi-hole, even if no recent checkbox change occurred. Subsequent actions run on state changes, failed-action retries, or the configured reconciliation interval.

If a Pi-hole instance fails, the action handler attempts the other enabled instances. A control is considered successfully applied only when all enabled instances succeed. Failed controls are retried on subsequent polling cycles; already-correct rules are skipped.

This integration does **not** turn off Pi-hole's global ad-blocking functionality. It modifies only the configured domain rules. There is no time-based schedule in this version.

## Prerequisites

- A Skylight Calendar and an account with access to its lists.
- One or more Pi-hole **v6** instances with REST API access.
- Python 3.14 for local development (initial development version: 3.14.0).
- Network access from the application to the Skylight cloud and each enabled Pi-hole API.
- Docker Engine in Swarm mode and optionally Portainer for production deployment.

The initial release uses the following direct dependencies in `requirements.txt`:

```text
pyskylight==0.6.0
requests==2.34.2
```

## Configure Skylight and Pi-hole

### 1. Prepare the Skylight list

1. Open **Lists** on the Skylight Calendar.
2. Create a list named `Home Controls` (an **Other** list is suitable).
3. Add an item called `Block YouTube`.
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

### 2. Prepare Pi-hole

For each enabled Pi-hole instance:

1. Open the Pi-hole administration interface and navigate to **Domains**.
2. Create exact-match deny rules for the domains you want Skylight Bridge to manage, if they do not already exist.
3. Assign the rules to the appropriate Pi-hole client groups.
4. Leave the rules disabled initially if the Skylight checkbox is unchecked.
5. Obtain an API-capable credential. Prefer a Pi-hole application password where available; verify that it can read and update domain rules.

The service intentionally does not create missing rules or alter group memberships. If any required domain is missing from an instance, the action for that instance fails and is retried later.

For multiple Pi-hole servers, ensure each configured URL reaches the intended instance independently. Do not use two addresses that both route through a Swarm ingress load balancer to an arbitrary replica.

## Configuration reference

Copy [`config.example.json`](config.example.json) to `config.json` and replace the illustrative IDs, network addresses and secret names with those for your installation. Start with `dry_run: true`.

### Complete example: two Pi-hole instances

The primary instance is enabled and the secondary is disabled in this example. All IDs and addresses below are illustrative.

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
      "item_id": "[ITEM-ID]",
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
| `dry_run` | boolean | `true` | Read real API state and report intended changes without writing domain rules. Set to `false` to enable live actions. |
| `log_level` | string | `"INFO"` | Python logging level, such as `DEBUG`, `INFO`, `WARNING`, or `ERROR`. |
| `reconciliation_interval` | number | `300` | Seconds between successful periodic reconciliations for each control. Must be positive. |

Recommended starting values are a 30-second polling interval and a 300-second reconciliation interval. During testing, 10 and 30–60 seconds respectively can make results easier to observe. The unofficial Skylight API's rate limits are not confirmed; avoid unnecessarily aggressive polling.

Dry run still requires working credentials, API connectivity and existing Pi-hole domain rules. It tests the read and comparison paths, not the write permissions or successful application of live updates.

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
| `action` | string | `"pihole_domain_block"` | Action handler name. This is the only currently implemented action. |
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

`domains` is an array of exact domain names to manage on **every enabled Pi-hole instance**. Do not include URL schemes, paths or wildcard expressions. The current handler supports exact deny rules only, not regex rules or per-control Pi-hole targeting.

A checked item enables these rules. An unchecked item disables them. Disabling a deny rule does not override other independent Pi-hole blocklists or allow/deny rules.

### Example: add a second control

Add another item to the same Skylight list, obtain its item ID, and create the corresponding exact deny rules in Pi-hole first. Then replace the `controls` array with an expanded array like this:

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

In Swarm, create a new versioned config object and update the stack to reference it. An image rebuild is not required for configuration-only changes.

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

### 1. Build the image

Run on a Docker host with the project source available:

```bash
docker build --pull -t skylight-bridge:0.1.0 .
```

Smoke tests:

```bash
docker run --rm skylight-bridge:0.1.0 python --version
docker run --rm skylight-bridge:0.1.0 python -m pip check
docker run --rm skylight-bridge:0.1.0 id
docker run --rm skylight-bridge:0.1.0 python -c "from pathlib import Path; assert not Path('/app/config.json').exists(); assert not Path('/run/secrets/skylight_password').exists(); print('PASS')"
```

The expected UID/GID is `10001`. A pip cache permission warning on the non-root image is harmless if the dependency check reports no broken requirements. A build warning about `CREDENTIAL_MODE` is also harmless when its value is just `secrets`, not a credential.

### 2. Create Swarm configs and secrets

In Portainer, select the Swarm environment and open **Configs → Add config**. Create `skylight_bridge_config_v1` using the complete customized `config.json` with dry-run mode enabled.

Under **Secrets → Add secret**, create `skylight_email`, `skylight_password`, and the secret for each enabled Pi-hole instance. Use the actual secret values in Portainer, not in the stack YAML. The disabled secondary server does not require a secret yet.

### 3. Deploy the stack

Create a Portainer stack named `skylight-bridge` using the following example. Adapt secret names to your JSON configuration and replace `YOUR_SWARM_NODE` with the hostname of the node where the image was built (check `docker node ls` on a manager). If the image is available in a registry to all eligible nodes, the placement constraint may be unnecessary.

```yaml
version: "3.8"

services:
  bridge:
    image: skylight-bridge:0.1.0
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
docker stack deploy --resolve-image never -c docker-compose.yml skylight-bridge
```

The `--resolve-image never` option is useful for a locally built image that is not published to a registry. Building an image on one Swarm node does not make it available on other nodes.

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

## Testing and troubleshooting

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

Examples are abbreviated; the actual handler processes all configured domains. Unchanged polling cycles are normally logged at DEBUG level.

### Validation checklist

- [ ] The Skylight item remains visible and can be checked and unchecked.
- [ ] Frame, list and item IDs match the configuration.
- [ ] Dry-run actions succeed against every enabled Pi-hole instance.
- [ ] Checking the item in live mode enables the expected deny rules.
- [ ] Unchecking the item disables those rules.
- [ ] DNS queries to each enabled Pi-hole behave as expected.
- [ ] Manual rule changes are corrected at the next reconciliation.
- [ ] An unreachable Pi-hole produces an error and retries without crashing the monitor.
- [ ] Container restarts authenticate without prompts and reconcile the current checkbox state.
- [ ] Normal Pi-hole ad blocking remains active.

A direct DNS query can help verify the rule behavior independently of browser caches (replace the example address with your Pi-hole DNS server):

```bash
nslookup youtube.com 192.168.1.10
```

A blocked response may be `0.0.0.0`, `NXDOMAIN` or another response depending on your Pi-hole blocking mode.

### Common issues

| Symptom | What to check |
| --- | --- |
| `Required Docker secret missing` | Confirm external secret exists, service mounts it with the expected target filename, and `CREDENTIAL_MODE` is set appropriately. |
| Permission denied reading config or secret | Verify mount ownership matches the container UID/GID `10001` and file permissions permit reads. |
| `Control missing or invalid` | Verify IDs; check that the item was not deleted or recreated and that its completion state is valid. |
| `Missing domain rules` | Create every configured exact deny rule on the affected instance, with the correct group assignments. |
| Pi-hole authentication failure | Check password, application-password permissions, base URL and API version. |
| HTTP connection refused or timeout | Check Pi-hole availability, port, network routing and firewall settings. The service retries failed actions. |
| Service task rejected / image not found | Check that the local image exists on the node selected by the placement constraint, or publish to an accessible registry. |
| Checkbox changes but no DNS rules change | Confirm `dry_run` is `false`; check instance and control `enabled` settings and the logs. |
| DNS rules update but YouTube still loads | Check client DNS, Pi-hole groups, cached DNS, browser secure DNS, VPNs, existing connections and other required service domains. |
| Rules unexpectedly change back | Skylight is authoritative during reconciliation. Check for competing bridge processes, schedulers or overlapping control domains. |

### Restart and rollback

Force a service restart to verify unattended startup and reconciliation:

```bash
docker service update --force skylight-bridge_bridge
```

To stop live changes, switch the stack back to its dry-run config and redeploy, or temporarily scale the service to zero:

```bash
docker service scale skylight-bridge_bridge=0
```

**Stopping the service, disabling a control or switching to dry-run does not undo existing Pi-hole rule changes.** After stopping live writes, manually restore the affected rules to their desired state if needed. To resume a scaled-down service, scale it to one replica again or redeploy the intended stack.

## Security and limitations

- Skylight authentication and polling use an unofficial cloud API; availability, API compatibility, rate limits and long-term authentication behavior are not guaranteed.
- The control is not instant: changes take effect after Skylight sync, the next poll and downstream processing.
- Anyone authorized to edit the control item on Skylight can change the desired network state. A checkbox is not a separate access-control mechanism.
- Docker secrets protect credential storage and mounting, but HTTP connections to Pi-hole still transmit authentication data without transport encryption. Prefer trusted HTTPS and keep the Pi-hole API on a trusted network. Do not disable TLS verification to work around certificate errors.
- DNS-based blocking is not comprehensive content filtering. Other DNS resolvers, secure DNS, VPNs, cached responses and additional service domains can affect enforcement. This is not a tamper-proof parental-control or security boundary.
- Rules are exact-match entries; the supplied examples are not exhaustive domain lists. Group membership and other Pi-hole rules affect client behavior.
- Configuration is read at startup. Disabled controls and instances are not automatically restored or cleaned up.
- Pi-hole updates are not atomic across domains or servers. A partial failure may temporarily leave different rule states; retries and reconciliation aim to converge them.
- The initial local-image deployment is pinned to one Swarm node; automatic failover requires an image available to other eligible nodes.

## Project structure and roadmap

```text
skylight-bridge/
├── actions/
│   ├── __init__.py
│   └── pihole.py            # Pi-hole action implementation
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
└── README.md
```

Local development may also include `test_skylight.py`, `skylight_monitor.py`, `test_pihole.py`, and `test_pihole_action.py` for manual API and integration checks.

### Planned enhancements

- Generic HTTP/REST action handler for other local services.
- Home Assistant and MQTT integrations.
- More generic handler interfaces for action-specific parameters.
- Optional one-shot command controls in addition to persistent toggles.
- Improved automated tests, health reporting and configuration validation.
- Trusted HTTPS for local API traffic.
- Container registry publishing and CI/CD for repeatable image builds and Swarm failover.

Only `toggle` controls with the `pihole_domain_block` action are implemented in the initial release. The proposed enhancements are not currently supported by the configuration parser and action dispatcher.

## Related projects and documentation

- [Skylight](https://myskylight.com/)
- [pyskylight](https://github.com/dknowles2/pyskylight) — unofficial Skylight Python client
- [Pi-hole documentation](https://docs.pi-hole.net/)
- [Docker Swarm secrets](https://docs.docker.com/engine/swarm/secrets/)
- [Docker Swarm configs](https://docs.docker.com/engine/swarm/configs/)
- [Portainer documentation](https://docs.portainer.io/)
