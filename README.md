# PiBoundHQ

*Pi-hole & Unbound. Unified.*

Formerly **TwinHole**. The project is now PiBoundHQ; existing releases, settings and agents remain compatible.

A self-hosted dashboard built for one to four Pi-hole v6 servers and Unbound resolvers. PiBoundHQ combines DNS statistics, blocking activity, health monitoring and infrastructure alerts in one local interface.

![PiBoundHQ dashboard displaying clearly labelled sample data](docs/screenshots/dashboard.png)

The screenshot uses synthetic demo data. The [Tests workflow](https://github.com/darkhstar-star/PiBoundHQ/actions/workflows/tests.yml) regenerates a screenshot artifact.

**Current version: 4.2.0** · Python 3.11+ · Docker / TrueNAS

## Features

- Persistent admin/viewer accounts, profile menu and optional authenticator-app two-factor authentication.
- Observed availability, separate IPv4/IPv6 listeners, optional randomized recursion checks, per-server maintenance windows and HTTPS heartbeat.

- Combined and per-server Pi-hole statistics, query logs, client and domain activity.
- DNS redundancy monitoring, DNSSEC checks, resolver latency and optional native Unbound statistics.
- Historical analytics, list freshness, configuration comparison and incident history.
- SMTP, HTTPS webhooks, ntfy and Discord notifications.
- Opt-in maintenance: Gravity updates, DNS restarts, bounded blocking pauses, re-enable blocking and separately enabled log deletion; sequential safety checks and local audit history.
- Opt-in additive configuration synchronization, configuration snapshots and Prometheus metrics.
- Light/dark/system appearance, eight colour presets, custom accent picker and customizable widgets.

Monitoring is read-only by default. Agent-based statistics and source-path checks require optional monitoring agents. PiBoundHQ does not need external analytics services, frontend CDNs or third-party Python packages.

## Quick install — Docker Compose

For new installations, use the prebuilt AMD64/ARM64 dashboard image from GitHub Container Registry (available once the 4.2.0 release image is published and made public):

```bash
mkdir piboundhq && cd piboundhq
curl -fL https://raw.githubusercontent.com/darkhstar-star/PiBoundHQ/v4.2.0/compose.registry.yaml -o compose.yaml
docker compose pull
docker compose up -d
docker compose logs twinhole
```

The Compose file pins the 4.2.0 image by default; set `PIBOUNDHQ_IMAGE` in a private `.env` to select another version or digest. No dashboard password is required in that file. Existing installations must keep their original project and data volume; follow the [upgrade guide](UPGRADE-4.2.0.md), not the fresh-install commands.

For a source build (including before the registry image is available), use the original `compose.yaml` in the cloned repository. See [INSTALL.md](INSTALL.md).

Open **http://YOUR_SERVER_IP:8088**. Create the administrator using the private one-time setup code in the container logs, then sign in as **admin** with your chosen password. Existing installations retain their current login. In Connection settings, choose the server count and add the addresses and application passwords of one to four Pi-hole v6 instances.

## Upgrading from TwinHole

Keep the existing installation directory, Compose project/service name, persistent `/data` mount, `.env` and monitoring-agent service. Legacy `TWINHOLE_*` environment variables, `twinhole-data` volume, agent paths, preference keys and Prometheus metric names are deliberately retained for compatibility. Do not create a new app or move the data volume just to change the displayed name.

Update the remote in the existing checkout with `git remote set-url origin https://github.com/darkhstar-star/PiBoundHQ.git`, then follow the installation manual’s normal upgrade steps.

## Documentation

- [Installation manual](INSTALL.md) — Docker Compose, TrueNAS, updates and troubleshooting.
- [Current upgrade guide](UPGRADE-4.2.0.md) — monitoring, accounts and two-factor authentication.
- [Monitoring agents](AGENT-SETUP.md) — Raspberry Pi and TrueNAS setup.
- [TrueNAS migration](MIGRATE-TO-TRUENAS.md) — advanced migration from an existing Compose installation.
- [Feature reference](REFERENCE.md) — data semantics, monitoring and limitations.

Upgrading from TwinHole? Read the [4.0.0 compatibility notes](UPGRADE-4.0.0.md). Older guides remain available in the [versioned v4.2.0 source archive](https://github.com/darkhstar-star/PiBoundHQ/tree/v4.2.0) and [release history](https://github.com/darkhstar-star/PiBoundHQ/releases).

Open `preview.html` in your browser for an interactive demonstration using explicitly labelled sample data.

## Development

[![Tests](https://github.com/darkhstar-star/PiBoundHQ/actions/workflows/tests.yml/badge.svg)](https://github.com/darkhstar-star/PiBoundHQ/actions/workflows/tests.yml)

```bash
python3 -m unittest discover -s tests -v
node tests/test_frontend.cjs
```

Python is required for the backend; Node.js is needed only for frontend tests. The Docker image can be built from source; the release workflow builds, smoke-tests and publishes multi-architecture images on stable version tags. The release was tested with mocked services and has not been validated against every live Pi-hole/Unbound deployment.

## Security and privacy

Keep this dashboard on a trusted LAN or behind HTTPS/private VPN access. Do not expose it directly on the public internet. Keep `.env`, the persistent `/data` volume, agent tokens and backups private. Use separate Pi-hole app passwords. Configuration synchronization is read-only until writes are explicitly enabled.

PiBoundHQ is an independent project and is not affiliated with Pi-hole or NLnet Labs.

## License and contributions

[![License: MITNC-1.1](https://img.shields.io/badge/License-MITNC--1.1-red.svg)](LICENSE)

PiBoundHQ is source-available under the [MIT + No Capture License (MITNC-1.1)](LICENSE). It permits use, modification, forks, redistribution and commercial use subject to its notice requirements and exclusions. See the license for the AI-related exclusions and reserved text and data mining rights. This is not an OSI-approved open-source license.

Versions previously released under the MIT License, including earlier TwinHole releases, remain available under their original terms. The new license applies to this revision and subsequent releases carrying it.

Forks, bug reports and pull requests are welcome. The repository owner maintains the `main` branch and decides which contributions to merge.

See [Releases](https://github.com/darkhstar-star/PiBoundHQ/releases) for versioned source downloads and release notes.
