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

Update the remote in the existing checkout with `git remote set-url origin https://github.com/darkhstar-star/piboundhq.git`, then follow the installation manual’s normal upgrade steps.

## Documentation

- **[4.2.0 monitoring and accounts](UPGRADE-4.2.0.md)** — availability, maintenance, user accounts and two-factor authentication.

- **[4.1.0 distribution and upgrade notes](UPGRADE-4.1.0.md)** — registry images, tags, migration and rollback.

- **[4.0.0 rebrand and upgrade notes](UPGRADE-4.0.0.md)** — compatibility, migration and the new repository name.

- **[3.3.2 agent monitoring improvements](UPGRADE-3.3.2.md)** — Docker native statistics, permission fixes and diagnostics.

- **[Installation manual](INSTALL.md)** — Docker Compose, TrueNAS Custom Apps, configuration, updates and troubleshooting.
- **[3.3.1 first-run and UI improvements](UPGRADE-3.3.1.md)** — administrator setup, credential fields, action buttons and readable system metrics.
- **[Maintenance and multi-server upgrade](UPGRADE-3.3.md)** — one to four servers, pair selection, maintenance permissions and safeguards.
- **[Set up a monitoring agent](AGENT-SETUP.md)** — guided installation on Raspberry Pi and TrueNAS.
- [Infrastructure reference](UPGRADE-3.2.md) — DNSSEC, notifications and configuration sync.
- [Migrate an existing Compose installation to TrueNAS Apps](MIGRATE-TO-TRUENAS.md) — advanced migration only.
- [Full feature reference](REFERENCE.md) — monitoring details, data semantics and historical release notes.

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

PiBoundHQ is open source under the [MIT License](LICENSE), including earlier versions released as TwinHole. You are free to use, modify, fork and redistribute it, including commercially, subject to the license notice requirements.

Forks, bug reports and pull requests are welcome. The repository owner maintains the `main` branch and decides which contributions to merge.

See [Releases](https://github.com/darkhstar-star/piboundhq/releases) for versioned source downloads and release notes.
