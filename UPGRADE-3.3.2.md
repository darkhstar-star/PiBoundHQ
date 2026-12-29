# TwinHole 3.3.2 — monitoring agents

- Docker agents include unbound-control and use a local Unix socket for native statistics.
- Source files are explicitly readable by the non-root agent; private token files are excluded from builds.
- The dashboard distinguishes disabled, missing client, permission denied, unavailable socket, timeout and invalid statistics from successful collection.
- The local --check-unbound command diagnoses stats without transmitting anything.
- Updated Raspberry Pi, Docker and TrueNAS setup guides.

## Upgrade without losing data

Back up the existing dashboard data and private agent configurations. Build the dashboard
with `docker compose up -d --build` or build a local TrueNAS image tagged
`twinhole:3.3.2` and update only the image field in its existing custom app YAML.
Retain existing ports, environment and volumes. Hard-refresh the browser.

Existing agents and their tokens remain compatible. For a Raspberry Pi, copy the new
agent.py, dnschecks.py and installer alongside the existing private agent.json,
then run the installer. To upgrade a Docker agent, use the new Dockerfile.agent and
unbound-client.conf, rebuild with a fresh tag, and retain the existing token,
network mode, socket mount and group permissions. If an old agent has a custom
unbound_control command, that explicit command remains in use. No token rotation
is required unless a secret was exposed.

Read the [full agent setup guide](AGENT-SETUP.md) for precise local socket
configuration, diagnostic commands and TrueNAS deployment details.
