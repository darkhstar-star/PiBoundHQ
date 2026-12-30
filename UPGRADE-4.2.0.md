# PiBoundHQ 4.2.0 — monitoring and accounts

Keep your existing app, project name, service name and persistent /data mount. Back up the entire persistent volume, including account, password, monitoring and notification files, before upgrading. Registry distribution and local build instructions are unchanged. Set the image to `ghcr.io/darkhstar-star/piboundhq:4.2.0` only after publication. Retain the previous image for rollback.

## Accounts and profile

Sign in with the existing admin password. The new top-right profile menu provides individual password changes, sign out, user creation and removal. Administrators can create other administrators or read-only viewers. The original admin cannot be removed. Legacy environment-supplied viewers retain their access; remove them from the deployment environment to revoke legacy access. Viewer accounts cannot change infrastructure configuration. Existing Basic API authentication is retained for automation only for accounts without 2FA (including Prometheus); use a separate read-only non-2FA account for that purpose. Browser sessions expire after 12 hours or container restart. Password changes revoke sessions.

Enable authenticator-app TOTP from your profile: enter your password, manually add the displayed Base32 secret in an authenticator app as a time-based six-digit token, and verify a code. Save the eight single-use recovery codes before signing in again. Wait until the next code if the enrollment code was just used. No external authentication service is contacted. OTP secrets are readable by the dashboard process and stored in the protected volume; recovery codes and passwords are hashed. Protect volume backups and use HTTPS (set TWINHOLE_COOKIE_SECURE=1 when accessed exclusively over HTTPS). Plain HTTP is not encrypted. Never expose the dashboard directly to the internet. If you lose both authenticator and recovery codes, restore a protected account backup with the dashboard stopped. Existing agent tokens are unchanged. Rolling back to 4.1.0 disables the new account and 2FA enforcement; do not roll back while relying on those protections without restricting access first.

## Operations

Infrastructure → Availability and maintenance:
- Uptime shows available samples out of observed samples over 1/7/30 days; collecting starts after upgrade. Gaps, missing readings and active maintenance are excluded. This is not a continuous SLA measure.
- Set separate private IPv4 / IPv6 DNS listener addresses with optional #port. Existing private DNS listener is the default for its own family. No automatic IPv6 discovery, no guarantee every client uses either listener.
- Optional random-name recursion test expects NXDOMAIN from example.com. DNSSEC negative-cache synthesis can answer a random name without a new upstream query; this is a useful diagnostic, not conclusive cold-recursion proof.
- Maintenance windows suppress new server-specific fast email and advanced incidents, including direct probes, temperature, memory and disk checks. Shared resolver and aggregate redundancy incidents remain active; notifications already queued before maintenance may still arrive. Windows persist through restart and expire on time.
- CPU, memory and disk thresholds use only readings available in Pi-hole API response fields; absent/unsupported values display unavailable. Disk utilization is not exposed by all Pi-hole versions or deployments; recognized Pi-hole DISK diagnostic warnings are surfaced separately (the Pi-hole-defined warning threshold may differ). Set 0 to disable the threshold. Advanced incident email/webhook delivery uses the existing notification settings.
- Optional HTTPS heartbeat sends a GET after each operations pass, even when a monitored resolver is offline. Configure a separate Uptime Kuma push monitor or HTTPS heartbeat service. Keep the URL private. Set monitoring timeout with margin for check duration. It confirms the worker is running, not that every resolver is healthy.

Native Unbound agents do not need reinstalling. Release checks cover mocked services and container startup, not every Pi-hole or sensor API variant. Verify on your own deployment before relying on alerts.
