# TwinHole

<img width="2335" height="1356" alt="image" src="https://github.com/user-attachments/assets/dd1eddc0-4851-4c02-83a2-cfa05060b671" />


A self-hosted dashboard built for two Pi-hole v6 servers and Unbound resolvers. TwinHole combines DNS statistics, blocking activity, health monitoring and infrastructure alerts in one local interface.

**Current version: 3.2.2** · Python 3.11+ · Docker / TrueNAS

## Features

- Combined and per-server Pi-hole statistics, query logs, client and domain activity.
- DNS redundancy monitoring, DNSSEC checks, resolver latency and optional native Unbound statistics.
- Historical analytics, list freshness, configuration comparison and incident history.
- SMTP, HTTPS webhooks, ntfy and Discord notifications.
- Opt-in additive configuration synchronization, configuration snapshots and Prometheus metrics.
- Light/dark/system appearance, eight colour presets, custom accent picker and customizable widgets.

Monitoring is read-only by default. Agent-based statistics and source-path checks require optional monitoring agents. TwinHole does not need external analytics services, frontend CDNs or third-party Python packages.

## Quick install — Docker Compose

Download or clone this private repository using your authorized GitHub account:

```bash
git clone https://github.com/darkhstar-star/twinhole.git
cd twinhole
cp .env.example .env
```

Edit `.env` and set a unique `DASHBOARD_PASSWORD` of at least 12 characters. Do not commit this file.

```bash
docker compose up -d --build
```

Open **http://YOUR_SERVER_IP:8088** and sign in as **admin** with your chosen password. In Connection settings, add the addresses and application passwords of both Pi-hole v6 instances.

## Documentation

- **[Installation manual](INSTALL.md)** — Docker Compose, TrueNAS Custom Apps, configuration, updates and troubleshooting.
- **[Set up a monitoring agent](AGENT-SETUP.md)** — guided installation on Raspberry Pi and TrueNAS.
- [Infrastructure reference](UPGRADE-3.2.md) — DNSSEC, notifications and configuration sync.
- [Migrate an existing Compose installation to TrueNAS Apps](MIGRATE-TO-TRUENAS.md) — advanced migration only.
- [Full feature reference](REFERENCE.md) — monitoring details, data semantics and historical release notes.

Open `preview.html` in your browser for an interactive demonstration using explicitly labelled sample data.

## Development

```bash
python3 -m unittest discover -s tests -v
node tests/test_frontend.cjs
```

Python is required for the backend; Node.js is needed only for frontend tests. The Docker image builds from the included source. The release was tested with mocked services and has not been validated against every live Pi-hole/Unbound deployment.

## Security and privacy

Keep this dashboard on a trusted LAN or behind HTTPS/private VPN access. Do not expose it directly on the public internet. Keep `.env`, the persistent `/data` volume, agent tokens and backups private. Use separate Pi-hole app passwords. Configuration synchronization is read-only until writes are explicitly enabled.

TwinHole is an independent project and is not affiliated with Pi-hole or NLnet Labs.
