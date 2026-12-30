# Put PiBoundHQ in the TrueNAS Apps list

This upgrades the dashboard and registers a new TrueNAS Custom App. Your two saved Pi-hole connections stay in the **same named Docker volume**. The old container is retained for rollback. The script never deletes containers, volumes, or app data.

These steps run in the **TrueNAS host shell**, not inside another app's container shell. They require access to Docker through sudo. The dashboard source folder, its `.env`, and the new image must remain on the NAS. This is a locally built image, not a published registry image; after reinstalling TrueNAS or resetting Docker storage, rebuild it before starting the app.

1. Extract the new archive **over your existing `twinhole` folder**. Keep your existing `.env` file. The archive contains `.env.example`, but no `.env`, so it does not replace your dashboard password. Keep a private backup of the old folder and data volume before upgrades.
2. In the TrueNAS shell, change to that exact folder (replace the example dataset path):

   ```sh
   cd /mnt/EXAMPLE_POOL/apps/twinhole
   sudo python3 prepare_truenas.py
   ```

   This inspects the existing Compose container, detects its actual `/data` volume and published port, builds `twinhole:4.0.0`, and writes **truenas-app.yaml**. The old dashboard keeps running during preparation. No credentials are printed or copied into the generated YAML. It references the existing `.env` by absolute path.

   If the helper cannot locate the old container because you changed directories or the Compose project name, find its ID:

   ```sh
   sudo docker ps -a --filter ancestor=twinhole:local
   ```

   Then run `sudo python3 prepare_truenas.py --container YOUR_CONTAINER_ID`.

3. After preparation succeeds, hand over the port:

   ```sh
   sudo python3 prepare_truenas.py --handover
   cat truenas-app.yaml
   ```

   Handover stops the old container and turns off its automatic restart so it cannot compete with the new app after a reboot. It preserves the original restart policy in `migration-state.json` for rollback. The dashboard is temporarily offline until the next step.

4. In the TrueNAS web interface, open **Apps → Discover Apps → ⋮ → Install via YAML**. Enter **twinhole** as the application name. Paste the complete contents of `truenas-app.yaml` and click **Save**. The generated file uses JSON syntax, which is valid YAML; paste all of it, including the outer braces. This installs a proper custom app using the already built local image and existing external data volume.
5. Wait for the app to show **Running** under **Apps**. Open the same dashboard URL and sign in using the same credentials. Your saved connections should already be present. Hard refresh with **Ctrl+Shift+R** to load the new interface. Verify query log and settings before considering the migration complete.

Do not run the old `docker compose up` after migration. Manage start, stop, and logs from TrueNAS Apps. Do not delete the original data volume: the TrueNAS app references it as an external volume. Keep `.env`, the source folder, and the generated app definition at their current locations. The generated definition includes a **Web UI** portal pointing to the existing dashboard port. If your TrueNAS build does not show that button for custom YAML apps, use your existing dashboard bookmark.

## If installation fails

1. Stop the new `twinhole` app in the TrueNAS UI if it was created. Ensure it is not holding the dashboard port.
2. From the source folder, run:

   ```sh
   sudo python3 prepare_truenas.py --rollback
   ```

This restores the old container's restart policy and starts it again with its original image. No volume changes are needed. Do not run both deployments at the same time.

## Later updates

Build an updated local image with a **new tag**, then edit the TrueNAS app YAML to use that tag and save. Keep `pull_policy: never` for local images. The app will retain its external data volume. Container images must be rebuilt on the same Docker daemon used by TrueNAS Apps.
