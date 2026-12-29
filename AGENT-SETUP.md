# Set up a monitoring agent

TwinHole can check one to four Pi-hole servers from its own container without agents. Install one agent on each Pi-hole network if you also want to verify that each source can actually contact its expected Unbound resolvers. Native Unbound statistics are optional.

## 1. In TwinHole

1. Open **Infrastructure → Monitoring agents**.
2. Select the Pi-hole which runs on the target device. The dashboard fills in the name, its own URL and configured resolver addresses where available.
3. Check the URL: it must be reachable **from that device**, preferably via HTTPS. If you use plain HTTP on your trusted LAN, explicitly select the HTTP option. Do not send tokens over untrusted networks.
4. For a Raspberry Pi with Unbound installed locally, optionally enable native statistics. For a TrueNAS path agent, leave that unchecked.
5. Click **Create agent & prepare download**, then **Download private agent ZIP**.

Do not share this ZIP: it includes the new agent token. Creating an agent using an existing ID revokes the old token.

## 2. Install on Raspberry Pi (or Linux with systemd)

Transfer the ZIP to the Pi's home directory using your normal SSH/SFTP client. Open an SSH session to that Pi. If Python 3 or unzip are missing on Raspberry Pi OS, install them with `sudo apt install python3 unzip`.

Run the exact commands displayed by TwinHole, or use these examples (replace the filename):

```bash
mkdir -p ~/twinhole-agent && chmod 700 ~/twinhole-agent
unzip ~/twinhole-agent-raspberry-pi.zip -d ~/twinhole-agent
cd ~/twinhole-agent
chmod 600 agent.json
python3 agent.py agent.json --once
```

If you see **Report accepted**, install the background service:

```bash
sudo sh install-agent.sh
```

It will start automatically on reboot. To see logs:

```bash
sudo journalctl -u twinhole-agent -n 30 --no-pager
```

This host must share the actual Pi-hole network context to verify the Pi-hole's paths. If native statistics are missing, test `sudo -u twinhole-agent unbound-control stats_noreset` and configure appropriate local control permissions. The DNS path checks work independently. Do not expose the control socket or make its keys world-readable.

## 3. Install on TrueNAS (optional second agent)

Create another agent using the applicable Pi-hole source, and download that ZIP. Copy it to a private dataset and extract it. Open **AGENT-START.txt** inside the ZIP for the exact Docker build and run commands. You will need the actual Pi-hole container name from `sudo docker ps`. This intentionally uses Pi-hole's container network namespace to measure its paths rather than the NAS host network. Do not install system packages directly on TrueNAS or give the agent Docker socket access.

The TrueNAS path-agent example does not collect native stats from a different Unbound container; that needs a separately configured local stats-only agent with restricted control access.

## 4. Verify

Return to **Infrastructure** and wait one or two minutes. A fresh agent appears in the live monitoring cards, and source-path results appear in the matrix.

If the test failed, check the URL, DNS/port/firewall and whether the HTTP or HTTPS selection is correct. If the ID already belongs to an existing agent on another host, use its existing ID only when deliberately rotating its token.
