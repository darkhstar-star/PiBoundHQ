# TwinHole 3.2.1 — infrastructure release

This update retains the existing two Pi-hole connections, SMTP settings and 90-day history. It introduces a separate infrastructure monitor and does not change Pi-hole or Unbound configuration automatically.

## Upgrade on TrueNAS

1. Back up the existing TwinHole application folder and persistent `/data` dataset/volume. Do not copy the example .env over your existing .env.
2. Extract these files into the existing TwinHole application folder, keeping the previous private .env. If you have a separate staging folder, use it for the build.
3. Build the image from the extracted directory:

   ```sh
   sudo docker build -t twinhole:3.2.1 .
   ```

4. In TrueNAS Apps, edit the existing custom TwinHole app. Change only the image tag to `twinhole:3.2.1`. Keep its existing port, environment variables, and persistent /data mount; retain `pull_policy: never` if present. Save/redeploy. Do not run migration again for an already migrated installation.
5. Hard-refresh your browser. Open **Infrastructure**, enable monitoring and save settings. The existing SMTP monitoring works without this change.
6. In **Connection settings**, enter the actual Pi-hole DNS listeners (for example 192.168.100.3#53 and 192.168.100.14#53 only if those are their actual listeners) and both actual Unbound endpoints including their ports. Do not use the examples blindly. Expected upstreams enable testing even if API discovery is unavailable.

Compose installations: `sudo docker compose up -d --build` from the existing project directory. Keep the existing named volume. Never use `docker compose down -v` during upgrade.

Rollback: redeploy the previous image tag with the same volume; the new advanced tables/files are separate and will be ignored by 3.1.1.

## Appearance

Choose a skin from the top bar (Ocean, Blue, Purple, Pink, Red, Amber, Green or Slate), or use the adjacent colour picker for a custom hue. The colour is adapted to readable light/dark shades. Preferences are local to the browser. Choose Ocean (default) to restore the original appearance.

## What the new infrastructure monitor does

- DNSSEC: a signed root NS lookup must return AD; the intentionally bogus dnssec-failed.org lookup must return SERVFAIL, and the same lookup with CD must succeed. If the test domain is unavailable with CD, the result is unknown, not a false validation failure. This is a functional sampled test, not a proof of every DNSSEC path.
- DNS timing: five consecutive root NS queries per reachable configured private upstream, p50/p95/p99 of successful replies. These may be served from cache and are not cold-recursion measurements; with five samples p95 and p99 normally coincide. Loopback resolvers cannot be probed from the dashboard's namespace.
- Host-side path verification: an optional agent checks configured targets from the Pi-hole's actual network namespace. Two agents are needed for verifying both Pi-hole sources. These checks do not prove Pi-hole FTL actually selected a given upstream; no failover exercise or service interruption is triggered.
- Redundancy status: healthy requires all expected source→resolver paths and configured Pi-hole DNS listeners to be observed healthy; otherwise degraded, critical or unknown according to available evidence. Agent data expires after 150 seconds; dashboard snapshots expire after 240 seconds.
- Native Unbound statistics: agent fetches approved metrics using unbound-control stats_noreset; includes interval cache hit rate and query rate when counter samples are comparable, lifetime cache hit rate, misses, latency, TCP, SERVFAIL, expired/bogus replies, uptime and cache memory where exposed. Enable extended-statistics in your Unbound configuration if metrics are absent. An agent's heartbeat does not guarantee that its control command works.
- Lists: Pi-hole's reported timestamps, domain counts, invalid counts, status codes, changes, and gravity age if exposed; status 3 means failed download with cache, 4 means failed without cache. The older Compare settings page remains available for differences between servers. Timestamp semantics depend on the Pi-hole API; timestamps alone do not prove a download occurred.
- Incidents: first observed advanced failure opens an incident, an explicit healthy result resolves it, and unknown does not close it. Acknowledgment marks the incident reviewed; it does not silence monitoring. History is kept for 90 days. Removed monitoring targets may leave an open historical incident; their previous health is not silently resolved.
- Query-rate anomaly: simple threshold (current reported frequency over three times previous sample and at least five greater with previous rate ≥1), not machine learning. No queries or domains are transmitted by the advanced notification worker.
- Webhooks: HTTPS only, TLS certificate verified, no redirects. JSON, ntfy plaintext topic URL and Discord payload formats. URL is kept server-side. The recipient receives incident labels, which may contain local resolver IPs and instance names. Only configure endpoints you trust. Existing SMTP can also deliver advanced incidents if selected and automatic SMTP is enabled. Quiet hours and maintenance mute advanced notifications (including SMTP selected on this page), not the legacy 3.1.1 fast alert worker. Queued notifications retry in future passes; the queue keeps the most recent 200 transitions. Times use the container timezone.
- Backups: optional scheduled read-only API snapshots of lists, rules, groups, clients, local DNS/CNAME, upstreams. Keep 14 copies. Partial snapshots are labeled when manually created; exports include per-server errors. These are configuration-reference JSON exports, not full Pi-hole Teleporter backups or a one-click restore. Keep volume backups and Teleporter exports separately.
- History: 90-day local minute samples for selected advanced metrics, bounded response (most recent 20,000 sample rows per export). Use CSV export for further analysis.
- Version notifications: installed and upstream version strings from Pi-hole API are displayed if exposed; a newer numeric stable release reported by Pi-hole opens an informational incident. Other differing versions are displayed only. No automatic updates.
- Custom dashboard layout: select Custom layout under Connection settings, then drag/reorder and show/hide widgets. Preferences stay in the browser.

## Install optional agents

Agent files: `agent.py`, `dnschecks.py`, `agent.example.json`, `twinhole-agent.service`.

On each Pi-hole host (or in the actual Pi-hole container network namespace) create a separate agent ID under Infrastructure → Monitoring agents. Choose the correct source (Pi-hole 1 or 2), or stats-only if you are running the agent solely for Unbound statistics. Copy the generated token; it is shown once and only its hash is stored by TwinHole.

Copy both Python scripts and the example configuration locally. Edit the configuration with your dashboard URL, agent ID/token, actual upstream IP#port targets, and local unbound-control argv. Example:

```json
{
  "url": "https://twinhole.example.internal",
  "id": "raspberry-pi",
  "token": "YOUR_GENERATED_AGENT_TOKEN",
  "targets": ["192.168.100.14#5335", "192.168.100.6#53"],
  "unbound_control": ["unbound-control"],
  "interval": 30
}
```

The example is not a verified map of your setup. For an HTTP-only trusted private connection, explicitly set `"allow_private_http": true`; HTTPS is recommended to protect the token. No dashboard admin password is needed. Use a protected token file (chmod 600, owned by agent account). Python 3.11+ is required; no third-party packages are needed.

Run a one-shot test:

```sh
python3 agent.py agent.json --once
```

Expect Report accepted. Check the Infrastructure page after its next background pass. Test native stats separately on the same host as the local account: `unbound-control stats_noreset`. Give the dedicated agent account only read access to required control socket/certificates, using your distribution's Unbound permissions. Do not expose Unbound's control socket or enable unauthenticated control over the network. The agent's command prefix is defined locally, not remotely; leave it as [] if only checking paths.

For Raspberry Pi, the included systemd unit is an example: place the scripts in /opt/twinhole-agent, create a dedicated unprivileged user named twinhole-agent, place the protected configuration at /etc/twinhole-agent.json, copy the service to /etc/systemd/system/twinhole-agent.service, then run `sudo systemctl daemon-reload` and `sudo systemctl enable --now twinhole-agent`. Ensure this user can read the config and execute the read-only local control query.

For TrueNAS, do not install packages into its base OS. Run the agent as a separate custom app/sidecar in the required network namespace using a Python image and read-only mounts for the agent scripts/config. If Unbound resides in another container, a stats-only agent beside it may be necessary. Exact container namespace/control permissions depend on your deployment; no Docker socket mount or privileged agent is required or recommended. If running on the NAS host namespace differs from the Pi-hole app namespace, configure the agent stats-only instead of declaring the path verified.

## Synchronization (manual, additive, opt-in)

Compare settings → Preview additions always reads both Pi-hole API configurations and maps group memberships by name rather than copying numeric IDs blindly. It displays missing entries, existing conflicts and target-only records (never deleted), and flags local DNS/CNAME differences for manual review. Export the plan as JSON.

Actual writes are disabled unless you explicitly add `TWINHOLE_ENABLE_WRITES=1` to the TwinHole environment and redeploy. On first use validate the Pi-hole API at each server's /api/docs and use a test entry. Pi-hole app password permission restrictions can reject writes. The program writes only new groups, lists, allow/deny exact/regex rules and clients; existing entries are not edited/deleted, local DNS/CNAME are not written, no gravity refresh or DNS restart is triggered. A matching fresh plan digest, explicit confirmation, complete config export and ≤100 additions are required. If a write is rejected, it stops and reports the partial result. Re-preview before retrying. No rollback or scheduled write synchronization is included. This is not a full replication engine.

## Monitoring integrations

- Existing /healthz is unauthenticated process liveness.
- /healthz/dns returns 200 when at least one configured Pi-hole listener passed a recent direct DNS check, otherwise 503 (including not configured).
- /healthz/redundancy returns 200 only for fully verified, fresh infrastructure redundancy. No data or secrets are exposed beyond a boolean.
- /metrics requires dashboard Basic authentication. Exposes Pi-hole API up, fresh agent up and available resolver p95 latency. Use an optional read-only account for Prometheus and secure transport.
- Optional viewer accounts: pass TWINHOLE_VIEWERS_JSON as a JSON map of username to password (minimum 12 characters). The admin is still admin; viewer logins cannot POST or download private configuration snapshots or read connection settings. Viewers can see DNS query data: grant access only to trusted household members. Environment values are visible to Docker administrators.

## Verification and limitations

Run `python3 -m unittest discover -s tests -v` and `node tests/test_frontend.cjs`. 55 Python checks are discovered, one network-listener integration suite/test skipped in the authoring environment; 26 JavaScript checks passed. The Python and JS are dependency-free. The standalone preview uses explicitly labeled sample data; live operations are disabled in demo mode.

Tests cover local logic and mocked API calls, not your actual two Pi-hole/Unbound versions, SMTP, webhook endpoints, or TrueNAS container permissions. Live deployment and write operations have not been performed. Always preview and test a harmless addition before enabling writes.

Not included in this release: destructive/scheduled synchronization, automatic restoration, actual failover shutdown testing, arbitrary numbers of Pi-hole instances, per-client anomaly detection, end-to-end cold-cache benchmarking or automated software upgrades.

Reference documentation: https://docs.pi-hole.net/api/ ; https://unbound.docs.nlnetlabs.nl/en/latest/manpages/unbound-control.html ; https://github.com/pi-hole/pi-hole/blob/master/gravity.sh
