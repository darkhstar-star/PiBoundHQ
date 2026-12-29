# TwinHole 3.3.1 — easier setup and maintenance UI

## Upgrade

Build the new image from the extracted source:

```bash
sudo docker build -t twinhole:3.3.1 .
```

Edit your existing TrueNAS Custom App and change only the image to `twinhole:3.3.1`. Retain the port, environment and persistent /data volume. Save, wait for the app to become healthy, and hard-refresh your browser. Existing Pi-hole connections, admin login, SMTP and historical data are retained.

## New installations: create the admin from the browser

No shared default password and no YAML password required.

1. Leave DASHBOARD_PASSWORD absent or empty when installing.
2. Open TwinHole. The first-run setup form asks for a private one-time setup code plus the new admin password.
3. Find the code in TrueNAS Apps → TwinHole → Logs (or `docker compose logs twinhole`).
4. Enter the code, choose a password of at least 12 characters, confirm, then sign in as **admin**.

Do this over HTTPS or on a trusted LAN. Do not expose an unconfigured dashboard or its container logs to untrusted users. The code is generated randomly, stored with restricted permissions, and removed after successful setup; the admin password is stored as a salted PBKDF2-SHA256 hash in /data/admin-auth.json. Back up the data volume securely.

### Existing installations

The existing DASHBOARD_PASSWORD environment variable continues to authenticate exactly as before until you choose to change it. Under Connection settings → Dashboard administrator, enter the current password and the new password twice. The stored credential then takes precedence over the environment variable. Sign in again with the new password. You can remove the legacy environment variable from your YAML on the next deployment.

When rolling back to a version before 3.3.1, the older release cannot read the stored admin hash, so configure its own legacy DASHBOARD_PASSWORD before redeploying. Protect the old image and the backup.

## Pi-hole API access

Each server now has a clearly marked **Pi-hole API app password** field. Pi-hole v6 uses app-password authentication to obtain an API session rather than a separate permanent API key. Use each server's own application password (Pi-hole → Settings → Web interface / API → Configure app password). A saved credential is not shown again; leave blank to keep it for the same URL.

The same credential is used for monitoring and authorized configuration/maintenance actions. The new permission banner shows the TwinHole deployment flags. Permission to change Pi-hole depends on both TwinHole administrator authorization and the Pi-hole API itself; see [3.3 maintenance guide](UPGRADE-3.3.md). No broader Pi-hole permission is enabled automatically.

## UI improvements

- Space below the overview tiles, including the infrastructure panel.
- Directly selectable maintenance action buttons in place of the action dropdown. Target selection, confirmation and sequential safety checks remain.
- System readings are displayed with one decimal place where appropriate; uptimes (seconds) show cumulative hours:minutes, for example 958948 seconds → 266:22 h:mm. Exact underlying values are retained in raw record details and CSV export.
- Explicit dashboard admin and Pi-hole API credential sections.

API actions still default to read-only (separate deployment opt-in).
