# PiBoundHQ 4.1.0 — distribution

This release adds prebuilt dashboard images for Linux AMD64 (Intel/AMD) and ARM64 (64-bit ARM, including Raspberry Pi with a 64-bit OS). It does not change the stored dashboard configuration, monitoring behavior, agent protocol or permissions.

## Image tags

Registry: `ghcr.io/darkhstar-star/piboundhq`

| Tag | Meaning |
| --- | --- |
| `4.1.0` | Specific stable release (recommended) |
| `4.1` | Most recently published release in the 4.1 series |
| `latest` | Most recently published stable release |

Pin a release tag, or for reproducibility pin its manifest digest. Do not rely on an alias for rollback. The registry workflow builds and smoke-tests both architectures on pull requests and main; stable release tags on main history also run regression tests and publish. It does not publish on pull requests or ordinary main commits. The optional monitoring-agent installation remains unchanged and is not included as a separate registry image in this release.

## Existing Docker Compose installation

Back up your existing source, private `.env` and persistent dashboard data. Keep the existing directory and Compose project name (including any custom `-p` or `COMPOSE_PROJECT_NAME`). Do not remove the data volume or create a new project to switch images.

The original `compose.yaml` still builds from source; existing update commands work as before. To switch to GHCR, obtain `compose.registry.yaml` from this release in the existing directory. If you have customized your Compose file, transfer all relevant settings (especially your existing /data mount, port and environment) into the registry file before starting. Compare the rendered configurations locally; they may contain credentials, so do not share their output.

```bash
docker compose -f compose.registry.yaml pull
docker compose -f compose.registry.yaml up -d
docker compose -f compose.registry.yaml ps
```

Use the same file and any original project option for future maintenance commands. The service remains `twinhole` and the named-volume key is `twinhole-data`; custom mounts must be preserved too. Set `PIBOUNDHQ_IMAGE` in your private .env or shell to select a version or digest. To update after changing the tag, repeat pull and up.

## Existing TrueNAS Custom App

1. Back up the existing persistent /data storage and record the existing image reference, app YAML and pull policy.
2. Edit the existing app, not a new app. Change the image to `ghcr.io/darkhstar-star/piboundhq:4.1.0`. Remove `pull_policy: never` (or use `pull_policy: always` to explicitly fetch).
3. Preserve the existing service name, port, environment, UID/GID and volume exactly. Save/redeploy.
4. Verify the app reaches Running, existing administrator login works, and previous connections, history, notifications and agents are present.

If the image is not yet public or cannot be pulled, keep your current deployment or continue building locally. No agents need reinstalling merely to switch the dashboard image.

## Rollback

Return to your previous working image reference and pull policy (or original local-build Compose file), preserving the same volume and project. Confirm data and settings before deleting any old image or backup. Do not run `docker compose down -v`.

## Release maintainer checklist

1. Merge the reviewed release changes into main and confirm the Tests and Container images workflows succeed.
2. Create and push a stable tag matching the application version (e.g. `v4.1.0`), then wait for the publishing workflow to finish. Do not republish older tags, because mutable aliases would move backwards.
3. For the first GHCR publication, review package settings and make the package public if GitHub initially creates it private. Verify an anonymous pull from a clean Docker environment. Repository visibility alone does not guarantee package visibility.
4. Inspect the multi-platform manifest and create the corresponding GitHub Release with links to these notes and the package. Verify version-specific installation instructions work. Never publish private configuration, credentials or runtime data.

The workflow checks the exact tag against the app and registry Compose versions, regression tests, image startup under the read-only/non-root setup, and the published manifest platforms. This is not a live Pi-hole/Unbound integration test.
