# TwinHole 3.3.0 — flexible servers and maintenance

## Upgrade TrueNAS

1. Download the updated source from GitHub. From the extracted folder build `sudo docker build -t twinhole:3.3.0 .`.
2. Edit the existing TrueNAS Custom App YAML; change the image to `twinhole:3.3.0`. Preserve the existing environment, port, and /data volume. Keep `pull_policy: never` if it is already set.
3. Save/redeploy. Hard-refresh the browser. The previous image is your rollback option; keep a protected backup of the data volume before changing the server count. If rolling back to 3.2.x, restore a two-server config from backup first.

## One to four Pi-holes

Open Connection settings. Choose 1–4, name each instance and supply its API URL and app password. Existing two-server configuration loads untouched. Blank passwords preserve prior credentials only for the same normalized URL. When removing a connection, TwinHole does not delete anything on Pi-hole; existing monitoring agents for a removed URL become stats-only. Add or remove sources through settings; retained agents follow the same URL if its index changes.

For comparison and one-way additive synchronization, select two distinct Pi-holes. With only one connection, the comparison navigation is hidden. Enter each actual private Pi-hole DNS listener IP and optional #port (not its upstream Unbound IP unless that is genuinely the listener). Active probes are from TwinHole, not from end-user clients; a successful probe is not a guarantee of failover at every device.

## Optional Maintenance permissions

Monitoring remains read-only. Add the following to the existing TwinHole environment mapping if you explicitly want maintenance actions:

```yaml
TWINHOLE_ENABLE_MAINTENANCE: "1"
```

For Docker Compose, set that variable in .env and recreate the container. This is separate from TWINHOLE_ENABLE_WRITES (additive configuration synchronization). Admin accounts only; viewers cannot run or view the maintenance audit.

Pi-hole must permit the relevant API action; check Settings → Web interface / API → Advanced settings → Permit destructive actions via API for Gravity/restarts/log deletion. Use Pi-hole v6 application passwords. Do not enable broader app_sudo permissions just for these actions. See the [Pi-hole API authentication](https://docs.pi-hole.net/api/auth/) and [FTL configuration](https://docs.pi-hole.net/ftldns/configfile/) references.

## Run maintenance

Open Maintenance, choose one or more Pi-holes, select the action and confirm.

- **Update Gravity:** runs each selected Pi-hole's gravity update API; checks API and direct DNS before/after. An acknowledged request plus healthy DNS does not guarantee every list downloaded successfully. Review list status afterward.
- **Restart DNS service:** invokes the documented Pi-hole FTL restart endpoint, not a NAS or Raspberry Pi reboot. For multiple configured servers, at least one *different* configured DNS listener must pass a live test before changing a server. Two consecutive healthy API/DNS checks are required before continuing. For a single Pi-hole, acknowledge temporary DNS downtime.
- **Temporarily pause blocking:** select 30 seconds, 1, 5 or 10 minutes. Requires blocking initially enabled; verifies the resulting timed state. If Pi-hole reports an invalid timer, TwinHole attempts to re-enable blocking and stops. A timeout or API failure is uncertain; check Pi-hole directly. Older Pi-hole releases may handle timers differently after a restart.
- **Enable blocking:** re-enables it on selected targets. Verify the resulting state in the dashboard.
- **Clear query logs:** permanently removes query history per Pi-hole's API semantics. Hidden/disabled unless `TWINHOLE_ENABLE_LOG_FLUSH: "1"` is also set. One server only, explicit typed confirmation.

Only one maintenance/sync/configuration mutation may run at a time. Jobs are not automatically retried; jobs stop on failure or uncertainty. Audit history is stored in /data/maintenance.json (up to 200 jobs, most recent 50 shown). Restarting TwinHole marks unfinished jobs interrupted. An HTTP timeout does not imply the action did not execute. Check the target before retrying.

Host reboot/shutdown and a standalone cache-flush endpoint are not included: Pi-hole version/container behavior varies, and restarting FTL is not equivalent to rebooting the host. No SSH, Docker socket or remote shell access is needed for API maintenance. Read-only data remains available even when permission is disabled.

## Status

Release tests use mocked Pi-hole responses. Verify on a noncritical target before using maintenance on production servers. No automatic failover test or maintenance action is run by installing 3.3.
