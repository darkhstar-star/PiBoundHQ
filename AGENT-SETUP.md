# Set up a monitoring agent

One agent per Pi-hole source checks that source's expected resolver paths. Native
Unbound statistics are optional and can be collected by the same agent if it can
access the local Unbound control socket. A stats-only agent is also supported.
All names, addresses, ports and paths below are examples; substitute your own.

## 1. Download your private agent bundle

1. Open **Infrastructure → Monitoring agents** and enable infrastructure monitoring.
2. Select the Pi-hole source (or **Unbound stats only**), use a unique agent ID,
   and verify the actual resolver IPs and ports.
3. Enter a dashboard URL that the agent can reach, ideally via HTTPS. For plain
   HTTP on a trusted LAN, explicitly select the HTTP option.
4. Select native statistics if desired, create the agent, and download the ZIP.
   Keep the ZIP and agent.json private. Reusing an ID revokes its previous token.

## 2. Raspberry Pi / systemd Linux

Copy the ZIP to the Pi using SSH/SFTP. Install Python 3 and unzip via your OS
package manager if needed. Replace the example ZIP filename with the actual one.

```sh
mkdir -p ~/twinhole-agent && chmod 700 ~/twinhole-agent
unzip ~/twinhole-agent-example-pi.zip -d ~/twinhole-agent
cd ~/twinhole-agent
chmod 600 agent.json
python3 agent.py agent.json --once
sudo sh install-agent.sh
```

The installer creates the dedicated non-root service account `twinhole-agent`
and installs a systemd service. Check logs with:

```sh
sudo journalctl -u twinhole-agent -n 30 --no-pager
```

### Local Unbound statistics

On Debian/Raspberry Pi OS, first check whether remote control already works:

```sh
sudo unbound-control stats_noreset
sudo -u twinhole-agent unbound-control stats_noreset
```

If the first fails, inspect the existing Unbound configuration (including files
under /etc/unbound/unbound.conf.d). Update the existing remote-control section,
or add it if absent. For a typical Debian installation a local socket is:

```yaml
remote-control:
    control-enable: yes
    control-interface: /run/unbound.ctl
```

In the existing server section enable extended and cumulative statistics:

```yaml
server:
    extended-statistics: yes
    statistics-cumulative: yes
```

Do not replace your existing DNS configuration or duplicate settings. Validate
with `sudo unbound-checkconf` before restarting Unbound if you changed its config.
The socket requires no network management port or TLS keys.

If the root test works but the agent test fails, inspect the socket's actual
owner/group and the agent's groups:

```sh
ls -l /run/unbound.ctl
id twinhole-agent
```

For a socket owned by group `unbound` with group read/write permission (e.g.
srw-rw----), run:

```sh
sudo usermod -aG unbound twinhole-agent
sudo systemctl restart twinhole-agent
sudo -u twinhole-agent unbound-control stats_noreset
sudo -u twinhole-agent python3 /opt/twinhole-agent/agent.py /etc/twinhole-agent.json --check-unbound
```

Use the actual restricted socket group, not root or a broad administrative group.
Changing only membership requires restarting the agent, not Unbound. If your
installation uses a custom socket or TLS client configuration, configure the
client locally and restrict its access. Never make keys or sockets world-readable.
Unbound's control socket grants administrative capabilities; PiBoundHQ's code only
calls stats_noreset and status, but this is not a read-only server-side ACL.

## 3. TrueNAS / Docker

Do not install packages or systemd services in the TrueNAS base OS.
Create a private Generic/POSIX dataset (example: /mnt/EXAMPLE_POOL/twinhole-agent).
Use a restricted owner and mode; on a fresh dedicated dataset with NFSv4
restricted ACLs, use the TrueNAS dataset and permissions UI to configure POSIX
ACLs and a private owner instead. Do not change the entire storage pool.

Copy and extract the ZIP on that dataset, using its actual filename:

```sh
sudo unzip /mnt/EXAMPLE_POOL/twinhole-agent/twinhole-agent-example-nas.zip -d /mnt/EXAMPLE_POOL/twinhole-agent
sudo chmod 700 /mnt/EXAMPLE_POOL/twinhole-agent
sudo chown 10001:10001 /mnt/EXAMPLE_POOL/twinhole-agent/agent.json
sudo chmod 600 /mnt/EXAMPLE_POOL/twinhole-agent/agent.json
sudo docker build -f /mnt/EXAMPLE_POOL/twinhole-agent/Dockerfile.agent -t twinhole-agent:4.0.0 /mnt/EXAMPLE_POOL/twinhole-agent
sudo docker ps --format 'table {{.Names}}\t{{.Image}}'
```

The image includes unbound-control and installs readable Python code, but runs
as UID/GID 10001. The bundle's .dockerignore excludes the private token and ZIP.
Keep the config outside the image. When using a terminal root shell, enter the
dataset with a separate cd command after sudo -i, or use absolute paths.

### Native Unbound statistics: prepare the local shared socket

Skip this subsection for path-only monitoring, and omit the extra control mount
and group from the deployment YAML. For native stats, select the option when
creating the bundle. This is a separate task from installing the agent.

These are instructions for a Docker-based Unbound with a Unix socket. Different
images use different config paths, run-as users and chroots. Inspect the running
container before making changes:

```sh
sudo docker inspect ACTUAL_UNBOUND_CONTAINER --format '{{.Config.Image}}'
sudo docker top ACTUAL_UNBOUND_CONTAINER -eo uid,gid,pid,args
sudo docker inspect ACTUAL_UNBOUND_CONTAINER --format '{{range .Mounts}}{{println .Source "->" .Destination}}{{end}}'
sudo docker exec ACTUAL_UNBOUND_CONTAINER unbound-checkconf -o username
sudo docker exec ACTUAL_UNBOUND_CONTAINER unbound-checkconf -o chroot
```

For example, the mvance/unbound image uses /opt/unbound/etc/unbound/unbound.conf,
often with a chroot at /opt/unbound/etc/unbound. Preserve the chroot and current
settings; use the actual image documentation if different. If the running
configuration is already on persistent storage, edit that source and back it up.
Otherwise copy the currently running configuration to a persistent host file;
for example:

```sh
sudo docker cp ACTUAL_UNBOUND_CONTAINER:/opt/unbound/etc/unbound/unbound.conf /mnt/EXAMPLE_POOL/unbound/unbound.conf
sudo cp /mnt/EXAMPLE_POOL/unbound/unbound.conf /mnt/EXAMPLE_POOL/unbound/unbound.conf.bak
```

Do not overwrite an existing persistent configuration. The copied generated
configuration keeps its current cache/thread values rather than auto-tuning.
Create a restricted control directory under an existing private dataset. Use
the **actual** Unbound UID/GID shown by docker top, not an assumed username:

```sh
sudo mkdir -p /mnt/EXAMPLE_POOL/unbound/control
sudo chown UNBOUND_UID:UNBOUND_GID /mnt/EXAMPLE_POOL/unbound/control
sudo chmod 750 /mnt/EXAMPLE_POOL/unbound/control
```

For mvance/unbound, update the existing remote-control section in the persistent
file (the full path lies inside the existing chroot):

```yaml
remote-control:
    control-enable: yes
    control-interface: /opt/unbound/etc/unbound/control/unbound.ctl
```

Enable extended-statistics and statistics-cumulative under its existing server
section as above. Back up the configuration and validate changes using
unbound-checkconf before applying wherever possible.

In **Apps → Unbound → Edit → Additional Storage**, keep existing mounts.
For the mvance example, add these host-path mounts:

| Host path | Container mount path | Read only |
|---|---|---|
| /mnt/EXAMPLE_POOL/unbound/unbound.conf | /opt/unbound/etc/unbound/unbound.conf | Yes |
| /mnt/EXAMPLE_POOL/unbound/control | /opt/unbound/etc/unbound/control | No |

If the config is already mounted correctly, do not duplicate that mount.
If TrueNAS refuses the individual file mount, consult the image's supported
persistent-config method before proceeding; don't cover its entire chroot with
an empty directory. If changing a live DNS resolver fails, restore the previous
configuration/mounts. Check the restarted resolver before proceeding:

```sh
sudo docker exec ACTUAL_UNBOUND_CONTAINER unbound-checkconf
sudo docker exec ACTUAL_UNBOUND_CONTAINER unbound-control stats_noreset
sudo ls -ln /mnt/EXAMPLE_POOL/unbound/control/
```

Verify ordinary DNS resolution too (e.g. drill @127.0.0.1 example.com for the
mvance image when it listens on port 53). The socket should have restricted
group read/write permissions. Record its **numeric** GID. The agent's
additional group must match that GID, not necessarily the daemon's GID.
Mount only the shared socket directory read-only into the agent, not the
resolver's full configuration or data directory. A read-only filesystem mount
does not make the socket protocol read-only. Grant access only to trusted agents.

The bundled Docker client config expects /control/unbound.ctl and is
automatically selected for the generated native-statistics setting. Test it
before deployment, replacing SOCKET_GID with the observed number:

```sh
sudo docker run --rm --network none --group-add SOCKET_GID \
  -v /mnt/EXAMPLE_POOL/unbound/control:/control:ro \
  -v /mnt/EXAMPLE_POOL/twinhole-agent/agent.json:/config/agent.json:ro \
  twinhole-agent:4.0.0 python agent.py /config/agent.json --check-unbound
```

### Deploy the agent

In TrueNAS Apps → Discover Apps → Install via YAML, use the following example.
Replace the Pi-hole container name obtained from docker ps, the paths, and
the placeholder socket GID. For a stats-only agent without a Pi-hole source,
omit network_mode and ensure the dashboard is reachable. For a path-only
agent, omit group_add and the /control mount.

```yaml
services:
  agent:
    image: twinhole-agent:4.0.0
    pull_policy: never
    restart: unless-stopped
    network_mode: "container:ACTUAL_PIHOLE_CONTAINER_NAME"
    read_only: true
    cap_drop: [ALL]
    security_opt: ["no-new-privileges:true"]
    group_add: ["SOCKET_GID"]
    tmpfs: ["/tmp"]
    volumes:
      - /mnt/EXAMPLE_POOL/twinhole-agent/agent.json:/config/agent.json:ro
      - /mnt/EXAMPLE_POOL/unbound/control:/control:ro
```

Sharing Pi-hole's actual network namespace verifies paths from that source.
A container recreated during Pi-hole updates may require agent redeployment.
The agent needs no exposed port, Docker socket or privileged mode.
For command-line deployment instead, see AGENT-START.txt in the bundle.

## 4. Verify and troubleshoot

Return to Infrastructure, allow one or two minutes, and check agent freshness,
native-statistics status, and the source-path matrix. Report accepted means
the report was received; it does not by itself prove stats collection succeeded.
A missing client, denied permissions, unavailable socket, timeout, invalid
stats or other control failure is reported separately from healthy DNS paths.

```sh
sudo docker ps -a --filter name=twinhole-agent
sudo docker logs --tail 30 ACTUAL_AGENT_CONTAINER
sudo docker exec ACTUAL_AGENT_CONTAINER python agent.py /config/agent.json --check-unbound
```

For Linux, use the systemd log and service-user diagnostic above. If you see
permission denied for /app/agent.py, rebuild the current Dockerfile (it fixes
source mode bits), use a fresh image tag and redeploy. An old agent can keep
working with the new dashboard; upgrade its code using the existing private
agent.json rather than rotating the token unnecessarily.
