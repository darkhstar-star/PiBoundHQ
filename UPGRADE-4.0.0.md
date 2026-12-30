# PiBoundHQ 4.0.0 — formerly TwinHole

PiBoundHQ is the new name for the same project. This release updates the dashboard branding, documentation, standalone sample preview and adds automated regression checks. It does not change the stored configuration or monitoring API.

## Before updating

Back up your existing source folder, private `.env` and persistent `/data` storage. Keep your existing installation directory, Compose project name and volume. Do not remove or recreate your volume to change the branding.

## Upgrade from 3.x

For an existing Git checkout, in the existing application directory:

```bash
git remote set-url origin https://github.com/darkhstar-star/PiBoundHQ.git
git pull --ff-only
docker compose up -d --build
```

For TrueNAS Custom Apps, build the image from the new source using `sudo docker build -t twinhole:4.0.0 .`; then update only the image field in the existing app YAML. Retain the environment, published ports and existing persistent volume. See [INSTALL.md](INSTALL.md).

After upgrading, verify the existing admin login, Pi-hole connections, historical data, agents and configured notifications. Hard-refresh the browser if the previous name is cached.

## Intentionally retained compatibility identifiers

- Compose service and local image names, and `twinhole-data` volume key.
- Existing `TWINHOLE_*` environment variables and Prometheus metric names.
- Agent service account, service name and filesystem paths.
- Browser preference storage keys and HTTP authentication realm.

Existing agents do not need reinstalling merely for the display-name change. Old release tags remain unchanged.

## Validation

Automated tests cover backend and frontend behavior with mocked services. A successful test run is not a substitute for testing your own live Pi-hole and Unbound deployment.
