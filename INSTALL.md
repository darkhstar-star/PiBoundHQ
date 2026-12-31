# PiBoundHQ installation manual

PiBoundHQ 4.2.0 supports one to four Pi-hole v6 instances, with optional Unbound resolver monitoring. The dashboard can be pulled from GHCR after release publication or built locally from source.

## Requirements

- A Docker host with Docker Compose v2, or TrueNAS Community Edition with Custom Apps support.
- One to four reachable Pi-hole v6 web APIs and application passwords.
- A free host port (8088 by default).
- Persistent storage for the dashboard configuration, monitoring history and snapshots.

## Registry install (recommended for new deployments after publication)

The dashboard image is `ghcr.io/darkhstar-star/piboundhq:4.2.0`, for AMD64 and ARM64. Docker selects the correct architecture automatically. A public package needs no login.

```bash
mkdir piboundhq && cd piboundhq
curl -fL https://raw.githubusercontent.com/darkhstar-star/PiBoundHQ/v4.2.0/compose.registry.yaml -o compose.yaml
docker compose pull
docker compose up -d
docker compose logs twinhole
```

Open the dashboard at port 8088. Use the private setup code printed in the logs and choose an administrator password. For options, create a private `.env` using the repository's `.env.example`. The image tag is pinned by default; set `PIBOUNDHQ_IMAGE` to a different full image reference when updating. For an existing installation, see the [4.2.0 upgrade instructions](UPGRADE-4.2.0.md) before switching to registry images.

### TrueNAS registry install

For a fresh Custom App, use the YAML at step 3 below, replacing `image: twinhole:4.2.0` with `image: ghcr.io/darkhstar-star/piboundhq:4.2.0` and removing `pull_policy: never`. No source checkout or local build is needed for the dashboard. For an existing Custom App, retain its existing app/service identity and volume; change only the image and pull policy as described in the upgrade guide.

## 1. Download the source (local-build alternative)

Clone the public GitHub repository, or use **Code → Download ZIP**. For a specific version, download the source archive from [Releases](https://github.com/darkhstar-star/PiBoundHQ/releases). No GitHub account is required to download public source code.

```bash
git clone https://github.com/darkhstar-star/PiBoundHQ.git
cd piboundhq
```

You can also extract the ZIP on your workstation and copy the project folder to your NAS dataset.

## 2. Install with Docker Compose

In the project directory:

```bash
cp .env.example .env
nano .env
```

Leave `DASHBOARD_PASSWORD` empty to create the account in the first-run wizard (or retain an existing value when upgrading). Leave `TWINHOLE_ENABLE_WRITES=0` for read-only mode. Optional: use `BIND_ADDRESS` to bind a specific trusted LAN address.

```bash
docker compose up -d --build
docker compose ps
docker compose logs --tail=50
```

If Docker requires elevated access on your host, use `sudo docker compose`. The app uses a named data volume and listens on host port 8088.

Open `http://YOUR_SERVER_IP:8088` on your trusted LAN or use HTTPS. The first-run wizard will ask for the private setup code printed in the container logs and a new password of at least 12 characters. Sign in as **admin** with that password. Existing legacy environment passwords still work until you change them under the top-right Profile menu.

## 3. Fresh installation on TrueNAS Custom Apps

For TrueNAS Community Edition:

1. Create a dataset for the PiBoundHQ source files, e.g. `/mnt/POOL/apps/twinhole`. Copy the extracted project into it.
2. Open the **TrueNAS host shell** (not a container shell) and run:

   ```bash
   cd /mnt/POOL/apps/twinhole
   sudo docker build -t twinhole:4.2.0 .
   ```

3. In TrueNAS, go to **Apps → Discover Apps → menu → Install via YAML** (wording may vary by version).
4. Set app name to `twinhole`. Use the example below; no dashboard password is required in YAML. If your existing instance already uses a data volume, do **not** create a different volume; follow the upgrade or migration instructions instead.

   ```yaml
   services:
     twinhole:
       image: twinhole:4.2.0
       pull_policy: never
       restart: unless-stopped
       ports:
         - "8088:8080"
       environment:
         TWINHOLE_ENABLE_WRITES: "0"
       volumes:
         - twinhole-data:/data
       read_only: true
       tmpfs:
         - /tmp
       cap_drop:
         - ALL
       security_opt:
         - no-new-privileges:true
   volumes:
     twinhole-data:
   ```

5. Save, wait for the app to reach Running, then open `http://TRUENAS_IP:8088`.

The application runs as UID/GID 10001. A named volume is recommended; if you use a host dataset instead, ensure the app user can write to it. Do not commit your edited YAML or credentials to GitHub. If a NAS interface uses a different Custom App workflow, configure the local image, ports, environment variables and persistent volume equivalently.

## 4. Connect Pi-hole and Unbound

- On each Pi-hole v6, enable expert settings and generate a dedicated application password under the web/API authentication settings.
- In PiBoundHQ's **Connection settings**, choose the number of servers (1–4) and enter their Pi-hole web interface addresses including custom ports and app passwords. Use each server's actual private DNS IP and optional `#port` separately.
- Enter expected Unbound upstream IPs with actual ports, e.g. `10.77.42.10#5335` and `10.77.42.11#53` (illustrative addresses only).
- Save the connections and verify the dashboard statistics and health checks.
- Open **Infrastructure**, enable monitoring and select thresholds. Native Unbound statistics and verified host-origin paths require the optional agents; see [detailed agent setup](AGENT-SETUP.md).

For alert emails, configure your SMTP provider in Connection settings, send a test message, enable automatic alerts, and save. Advanced infrastructure alert settings are accessible on the Infrastructure page.

## 5. Updating PiBoundHQ

If upgrading from TwinHole, retain your existing installation directory, Compose project name and existing volume. The legacy service names, environment variables and agent filenames are intentional for compatibility.

Back up the existing source folder and persistent `/data` storage first.

### Docker Compose

For registry-based deployments, see [4.2.0 upgrade instructions](UPGRADE-4.2.0.md). For local builds, fetch the newer source into your existing project (or extract the new archive over it), preserving `.env` and the existing volume. Rebuild:

```bash
docker compose up -d --build
```

### Existing TrueNAS Custom App

1. Copy updated files to your existing source directory.
2. Build the image using the new version tag, e.g. `sudo docker build -t twinhole:4.2.0 .`.
3. Edit the existing custom app YAML to point at the new image tag. Preserve the existing persistent storage, environment, port and `pull_policy: never`.
4. Save/redeploy. Hard-refresh the browser.

Do not uninstall the existing app or delete its volume to update it. To switch from a legacy Compose instance to the TrueNAS Apps interface, see [migration instructions](MIGRATE-TO-TRUENAS.md).

## 6. Troubleshooting

| Symptom | Check |
| --- | --- |
| App cannot start | Check container logs, data-volume permissions and whether port 8088 is occupied. Legacy non-empty DASHBOARD_PASSWORD must be at least 12 characters. |
| Pi-hole API unavailable | Verify the URL, app password and network route from the container. |
| Unbound stats unavailable | Use the native-statistics status and the agent --check-unbound command; verify socket group access (control protocol is administrative). |
| DNS redundancy unknown | Configure actual Pi-hole DNS listeners, expected upstreams and correctly placed path agents. |
| Email not delivered | Send a test, enable automatic alerts, review delivery diagnostics and confirm DNS/SMTP connectivity. |
| Upgrade lost configuration | Check the original persistent volume is still mounted as /data; don't recreate or delete storage. |
| Custom image cannot be pulled | Check the tag and package visibility. For registry images, remove `pull_policy: never`; alternatively build the image locally. |

## 7. Security

Use a private network, VPN, or correctly configured HTTPS reverse proxy. HTTP (including login cookies and Basic authentication) does not encrypt credentials. Enable TWINHOLE_COOKIE_SECURE=1 when exclusively using HTTPS. Avoid exposing the dashboard on the public internet. Do not commit runtime databases, `.env`, SMTP secrets, tokens, backups or generated TrueNAS app YAML. Keep write synchronization disabled unless you explicitly intend to perform a reviewed additive sync.

For a complete feature description and limitations, see [the reference](REFERENCE.md) and [historical infrastructure guide](https://github.com/darkhstar-star/PiBoundHQ/blob/v4.2.0/UPGRADE-3.2.md).

## Enable optional synchronization

PiBoundHQ is intentionally read-only by default. To permit manual **Apply additions**, set `TWINHOLE_ENABLE_WRITES: "1"` under the existing service's `environment:` mapping (or `TWINHOLE_ENABLE_WRITES=1` in the Compose environment file). Recreate the container using your normal deployment method. Keep the existing data volume. Preview and confirm additions; Pi-hole may independently reject writes depending on credentials and permissions. No automatic synchronization is enabled.

For monitoring agents, use the [guided setup](AGENT-SETUP.md).

## Maintenance console (optional)

See [historical maintenance guide](https://github.com/darkhstar-star/PiBoundHQ/blob/v4.2.0/UPGRADE-3.3.md). Enable `TWINHOLE_ENABLE_MAINTENANCE: "1"` only if you want administrator-confirmed maintenance. Log deletion has a separate opt-in. Monitoring and comparisons work without either option.

## Administrator setup and API credentials

See [accounts and profile](UPGRADE-4.2.0.md#accounts-and-profile). The first-run code can be found in TrueNAS Apps → your existing app → Logs, or with `docker compose logs twinhole`. Existing admin credentials are preserved. For Pi-hole maintenance/synchronization use the **Pi-hole API app password** field on each server card, not the dashboard password; permitted actions also require their respective PiBoundHQ deployment flags and Pi-hole permissions.
