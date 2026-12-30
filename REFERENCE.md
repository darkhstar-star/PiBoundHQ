# PiBoundHQ feature reference

This reference documents features introduced in earlier TwinHole releases. For current deployment instructions see [INSTALL.md](INSTALL.md) and [4.0.0 upgrade notes](UPGRADE-4.0.0.md).

## TwinHole 3.3.2

### New in 3.3.2

Native Unbound statistics in Docker, restricted socket setup instructions, and separate agent diagnostics. See [the agent setup guide](AGENT-SETUP.md).

### New in 3.3.1

- First-run admin enrollment with private container-log setup code, salted password hash and password management in Connection settings.
- Maintenance action buttons, explicit API credential guidance and one-decimal system readings with hours:minutes uptime.
- More dashboard card spacing.

### Previous 3.3.0 changes

- One to four Pi-holes with dynamic server filtering and pairwise comparisons and synchronization.
- Optional maintenance console with sequential DNS preflight/recovery checks, timed blocking pauses and audit history.
- TwinHole capitalization and readable dark-mode colour selector.

### Previous 3.2.2 changes

- Unified accent colours, clearer disabled controls and explicit synchronization permissions.
- Downloadable, preconfigured monitoring agents with Linux installer and TrueNAS guide.
- Local DNS/CNAME comparison ignores unrelated API response metadata.

Choose a preset skin or any custom accent colour from the top bar. The skin is layered over System, Light or Dark mode and saved in your browser. Health and DNS traffic colours remain fixed for clarity. Selecting Ocean restores the original skin.

**Start here: [UPGRADE-3.2.md](UPGRADE-3.2.md)** for this release, including the agent, infrastructure monitoring, sync safeguards and upgrade instructions. The feature history below documents the earlier version and still applies to its original functions.

A private, locally hosted dashboard for one to four Pi-hole v6 instances, including Raspberry Pi + TrueNAS. No analytics, CDN, runtime packages, or external frontend requests.

## Upgrade an existing installation (2.x/3.x → 3.3.2)

Keep your existing `.env` and persistent `/data` volume. Back up the current folder and copy the updated application files into the existing folder. Do not copy `.env.example` over `.env`.

- **Compose:** from your existing project directory, run `sudo docker compose up -d --build`.
- **TrueNAS Apps:** build a new image from the updated folder with `sudo docker build -t twinhole:3.3.2 .`. Edit the existing custom app YAML to use `image: twinhole:3.3.2` (retain its existing port, environment and volume settings), then save/redeploy it in the Apps UI. If you use `pull_policy: never`, retain that setting. Do not run the migration helper again for an already migrated app.

After upgrading, hard-refresh the browser. The theme selector in the header supports System, Light and Dark. Live updates are enabled by default; the dashboard-wide toggle pauses updates in this browser.

## Already running the first version?

Read **MIGRATE-TO-TRUENAS.md**. The included helper builds the update and generates a TrueNAS Custom App definition that preserves the existing data volume and dashboard password. It does not directly access your NAS from this chat.

## 3.1.1: faster automatic alerts and diagnostics

Automatic notifications now use independent active checks with a 10-second delay between rounds, rather than waiting for the slower full monitoring pass. The configured consecutive-check delay still applies. Actual interval includes check and SMTP response time. A confirmed problem is written to the persistent alert queue before delivery, so if SMTP is temporarily unavailable (including due to a DNS outage), a later successful delivery can include both the problem and its recovery. The queue retains up to 200 transitions. The diagnostic table under SMTP settings shows each check, confirmation count, queued events, last automatic evaluation, automatic delivery status and test delivery status separately. Explicit Expected upstreams are checked by the alert worker even when not listed in API statistics or when Pi-hole is offline. Enter each actual Unbound address with its port, for example `10.77.42.6#53, 10.77.42.14#5335` if these are your actual endpoints.

For testing, enable and save automatic alerts, select the appropriate check type, temporarily set consecutive failures to one, and wait until the target is shown as healthy under Automatic alert diagnostics before stopping the test service. Observe the diagnostic state, then restart the test service and allow the recovery checks to finish. Restore the normal alert delay afterward. A short service restart between checks can still be missed. Do not disable your only working DNS resolver to test.

## New in 3.1: SMTP email alerts

Open **Connection settings → SMTP email alerts**. Enter the SMTP server, port, TLS mode (STARTTLS on 587 or implicit TLS on 465 are common), username and password/app password if required, sender address and recipients. Save settings, then click **Send test email**. The test uses the saved settings and sends a real message even if automatic alerts are disabled. Automatic alerts are off by default. Once the test succeeds, enable automatic alerts and save again.

Select the checks you want: Pi-hole API unavailable, DNS resolver failures, or blocking disabled; optionally receive recovery notices. The default failure and recovery delay is two consecutive monitor rounds (10-second delay between dedicated rounds, plus check time). Missing results break the consecutive streak. One message batches changes detected together, repeated failure alerts are suppressed, and failed delivery is retried after a two-minute cooldown, including if the incident has recovered. An alert state file prevents repeated notifications after container restart. A changed destination or alert enable state resets incident tracking. SMTP uses the dashboard backend, so it continues monitoring without an open browser.

Optional: set **Pi-hole DNS address** for each Pi-hole in Connection settings to independently query its actual DNS listener from the dashboard. Use its private LAN IP and optional `#port`, e.g. `10.77.42.10#53`. Specify the Pi-hole's DNS service, not Unbound or an HTTP reverse proxy. These probes are grouped under DNS failure alerts. The existing upstream probes check private LAN resolver IPs only. API checks, root NS DNS probes and blocking status are separate; probes do not prove all domains resolve or that DNSSEC validates. If a probe is blocked by ACLs or firewall, TwinHole may correctly report that it cannot reach it from the Docker network.

SMTP credentials are written server-side to `/data/smtp.json` with file mode 0600; never returned to the browser. Alert state persists in `/data/smtp-alert-state.json`. Both files use the existing persistent volume. Protect volume backups. Passwords are saved as plain text in the protected volume, like the existing Pi-hole credentials. TLS certificate verification is required; no insecure plaintext SMTP is supported. Emails contain service labels and check states, not browsing/query details or credentials. Your chosen SMTP provider receives this email content. Acknowledgment by the SMTP server is not a guarantee of inbox delivery; check spam and server policies. If multiple recipients are configured and a relay accepts only some, a later retry can send another copy to an already accepted recipient.

Keep your Uptime Kuma monitoring: TwinHole cannot notify when its own container, TrueNAS host, network/internet path or SMTP provider is unavailable. Use an independent monitoring host for those situations.

## New in 3.0

- DNS health and topology: retrieves only the Pi-hole upstream configuration field, then merges addresses with observed query statistics. Unused addresses display **—** (no count reported), not an invented zero. If the endpoint is denied, optional expected upstream addresses in Connection settings can be used as a fallback and are explicitly marked as expected, not verified.
- Independent root NS checks from TwinHole to configured/observed private LAN resolver IPs (30-second delay between monitor rounds). These use standard DNS over UDP with TCP retry on truncated replies. They do not prove Pi-hole-to-Unbound connectivity, recursion beyond the cached response, or DNSSEC validation. Hostnames, public addresses and loopback are not actively probed. No configuration is sent externally.
- Sampled local history at minute resolution, retained for 90 days in `/data/monitor.sqlite3`. Includes all configured Pi-holes’ rolling counts, API latency, active clients and observed availability; DNS probe latency and availability; chart ranges and CSV export. Rolling totals are snapshots, not cumulative sums. No per-domain browsing history is added to SQLite.
- Read-only drift comparison of subscribed lists, allow/deny rules, groups and configured clients (matching logical names/addresses/types and checking enabled flags). Results for each source are independent; mismatches are not automatically fixed. Group membership and other configuration settings are not compared. No app_sudo or write access needed.
- Local health event log with state transitions for Pi-hole API, resolver checks and blocking status. SMTP alerts are available in 3.1; webhook/ntfy are not included.
- System version/host statistics when exposed by Pi-hole; optional fields are shown as unavailable rather than approximated. Browser preferences include sidebar collapse, fullscreen, navigation search, overview widget presets and snapshot refresh interval.

The archive and events start recording on upgrade and do not backfill previous history. Existing deployment credentials/volume are unchanged. Keep your `/data` mount writable for the container user; the base image continues running as UID 10001.

## What it shows

- Combined rolling 24-hour queries, blocked requests, weighted blocking percentage, and cached answers.
- Allowed and blocked traffic history; filter by either server.
- Separate server status, active clients, blocklist size, and API request latency.
- Top blocked and allowed domains. Combined rankings use the top 10 from each server and are approximate.
- Offline detection with clearly marked cached data. Unreachable servers are excluded from combined live totals.
- A clearly labelled demo mode, off by default. Demo values are never used as real data.

## Preview the design

Open `preview.html` in your browser for an interactive standalone demo. This preview uses sample data and cannot save connections. The Docker app starts with demo mode off.

## Start on your home server

1. Extract this folder to a dataset on TrueNAS, for example `/mnt/EXAMPLE_POOL/apps/twinhole` (adjust the pool name).
2. In the TrueNAS host shell, enter that folder:

   ```sh
   cd /mnt/EXAMPLE_POOL/apps/twinhole
   cp .env.example .env
   nano .env
   ```

3. Leave `DASHBOARD_PASSWORD` blank for new setups. The dashboard asks for a private code from the container logs and a new password of at least 12 characters. Use a password manager; do not reuse a Pi-hole admin password. Existing legacy environment passwords still work.
4. Build and start:

   ```sh
   sudo docker compose up -d --build
   ```

5. Open `http://YOUR-TRUENAS-IP:8088`. Sign in with username **admin** and the password you set.
6. Open **Connection settings**. Choose the server count and enter the URLs of your Pi-holes, including custom ports, and their app passwords. You can paste their `/admin/` addresses; the app normalizes them. Save and allow up to 30 seconds for the first checks.

Generate each app password in that Pi-hole's admin page: enable expert settings, then find **Settings → Web interface / API**. Pi-hole v6 supports a dedicated application password, including when the main account uses 2FA. Do not paste passwords into this chat.

Your actual server addresses are not prefilled. The app does not assume that the NAS management IP is also the Pi-hole URL. Use an address reachable **from the dashboard container**; `localhost` refers to that container. URLs through a reverse proxy can include a path prefix.

### TrueNAS Apps UI alternative

The supplied Compose file builds an image locally. If your TrueNAS custom-app UI does not accept `build`, build it from the host shell first:

```sh
sudo docker build -t twinhole:local .
```

Then create a custom app using image `twinhole:local`, container port `8080` mapped to host `8088`, a persistent writable volume at `/data`. The process runs as UID/GID **10001:10001**. A host-path dataset must grant that user write access. The provided Compose file uses a named volume to handle this automatically. Do not use the TrueNAS management port for the dashboard.

## Remote access and privacy

Use the dashboard's TrueNAS LAN IP through your existing Tailscale subnet routing, or another explicitly configured private route to that port. Tailscale installed only inside another app does not automatically expose this app. No router port forwarding is required when the private route works.

The app uses HTTP Basic authentication. Use it only on a trusted LAN or through an encrypted private path; plain HTTP does not encrypt credentials on the LAN. For other networks, put it behind an HTTPS reverse proxy. Do not expose port 8088 to the public internet. Pi-hole traffic stays between this container and your Pi-holes. TLS certificates are verified by default; the settings checkbox permits self-signed certificates only for the selected instance.

Pi-hole passwords are saved in plaintext in `/data/config.json` with file mode 0600, never returned to the browser or logged. The volume and backups must be protected. Dashboard credentials are supplied through the environment, visible to Docker administrators. The dashboard only reads Pi-hole statistics; it cannot disable blocking or edit Pi-hole configuration.

## Data semantics

Summary and blocking checks run with a three-second delay between polling rounds, in parallel for the two servers. Heavier overview details (traffic history, top domains, clients and upstreams) refresh every 15 seconds or later. The browser checks the shared snapshot every two seconds, only while the tab is visible and live updates are enabled. Actual latency depends on Pi-hole response times; this is near-real-time polling, not an event stream. Refresh fetches that snapshot immediately; it does not force extra Pi-hole requests. History and summary use Pi-hole's in-memory rolling window (normally 24 hours, shorter after an FTL restart or custom `maxHistory`). Active clients and blocklist domains are **not summed** because they may overlap. DNS retries count as separate requests; this dashboard does not deduplicate DNS traffic across servers. API request latency is HTTP response time, not DNS resolution latency or an Unbound health check.

Pi-hole privacy settings can remove domain names/history. Missing optional endpoints generate visible warnings; a failed summary marks the server unreachable. No long-term history is stored beyond Pi-hole's own data. Cached snapshots are kept in memory and reset when the container restarts.

## Maintenance

```sh
sudo docker compose logs --tail=100
sudo docker compose restart
sudo docker compose down
```

`down` preserves the named data volume. Do not add `-v` unless you intend to erase saved connections. Back up the Compose folder (including your private `.env`) and the data volume. Keep these backups private.

## Run locally without Docker

Python 3.11+ is required. Export your dashboard password in your terminal, then run `python3 server.py`. The default port is 8080. `DATA_DIR` and `PORT` are optional environment variables. Without a sufficiently long password, startup is refused.

## Detailed pages and interactions

- **Overview:** click a metric for queries or blocked domains; click a server name for system details; click a domain for its query history.
- **Domain activity:** top allowed/blocked domains, recent blocks, and domain-to-list lookup.
- **Query log:** domain/client filters, DNS type/status/reply/DNSSEC/upstream filters, time interval, on-disk history, independent per-server pagination, automatic five-second refresh for the newest live query page, with a pause toggle.
- **Clients:** top clients and top blocked clients. Open a row, then inspect that client's queries.
- **DNS & upstreams:** upstream destinations and response statistics, query types, blocking state and timer.
- **Network & DHCP:** devices/IPs/MAC addresses/vendors/interfaces, gateway, routes, and leases.
- **Lists & rules:** subscribed lists, exact/regex allow/deny rules, groups, configured clients, local DNS/CNAME records.
- **Historical data:** database summaries, traffic/client history, top domains/clients, upstreams and query types for up to 31 days per request.
- **System & health:** host, CPU/memory/load information, temperatures, versions, FTL, database, DNS/cache metrics, diagnostic messages, PADD summary, server API capabilities.
- **Server logs:** FTL, dnsmasq, and webserver logs. Optional continuation ID supports subsequent log reads.
- **API explorer:** all curated read-only sources, with full returned JSON so fields are available even when schemas vary by version.

Each table supports local search, sortable columns, pagination of loaded records, full row details, and CSV export of the filtered loaded rows. Query pagination fetches up to 200 rows **per server** per page. CSV does not export the entire database in one click. Formula-like CSV values are escaped. Tables intentionally do not merge distinct client, network, list, or configuration records from the two servers.

Raw server responses are available under **Full API response**. Nested system fields appear as key/value rows rather than relying on version-specific field names. Live query and log views refresh every five seconds; other live data views refresh every 15 seconds. Automatic refresh pauses for historical/older query pages, on-disk searches, log continuation, active filter/table input, open record dialogs, hidden tabs, or the live toggle. Static or historical sources are loaded on demand; the app does not continuously request every endpoint. Unsupported/restricted sources show an error for the affected server while the rest stay usable.

### Coverage and limits

The curated data sources cover monitoring and relevant configuration records. This is not an unrestricted API proxy. Passwords, session/token management, backup archives, full configuration dumps, DNS restart/flush operations, and editing rules are excluded. Sensitive named fields are redacted. App authentication is the only upstream POST. Pi-hole API endpoints vary by version; a source being listed here does not guarantee it exists or is accessible on your server. The authoritative API reference for your installation is at `YOUR_PIHOLE_URL/api/docs`.

Some table API responses are inherently capped by Pi-hole or the request limits. The device view requests up to 500 devices and 10 addresses per device. Top lists load 100 entries. Each response is limited to 8 MiB. Data-source cache entries expire after 4 seconds for queries/logs and 14 seconds for other detail sources. Historical views read Pi-hole's database; they do not collect new long-term history. Existing Pi-hole privacy and retention settings apply. API statistics do not directly measure Unbound process health.

## Validation

```sh
python3 -m unittest discover -s tests -v
node tests/test_frontend.cjs
```

**43 Python checks and 19 JavaScript checks passed** for this update. Automated checks cover the original dashboard behavior and the new refresh cadence. They cover session renewal, partial failures, stale data, credential redaction, dashboard authentication, query filter validation, time ranges, read-only endpoint restrictions, caching, volume-preserving migration generation, navigation handlers, row extraction, CSV safety, and query drill-downs.

The socket-based integration suite is included but was skipped because the authoring environment blocks network listeners. The JavaScript checks use a minimal DOM stub; they are not browser layout tests. The standalone preview can be opened locally in your own browser. This update has not been deployed to or tested against your actual TrueNAS/Pi-hole servers. Verify the custom app reaches Running and the new pages show live data after installation.

Official references:

- Pi-hole API overview and version-matched docs: https://docs.pi-hole.net/api/
- Pi-hole authentication: https://docs.pi-hole.net/api/auth/
- TrueNAS Custom App installation: https://apps.truenas.com/managing-apps/installing-custom-apps/
