# PiBoundHQ feature reference

For deployment and configuration, use the [installation manual](INSTALL.md), [monitoring agent guide](AGENT-SETUP.md) and [current upgrade guide](UPGRADE-4.2.0.md).

## Dashboard and data semantics

- Monitor one to four Pi-hole v6 servers. Combined query totals and blocked percentages use available live server statistics; unreachable servers are excluded and cached data is labelled.
- Pi-hole rolling query totals are snapshots, not cumulative counts. DNS retries are separate requests; PiBoundHQ does not deduplicate traffic across servers.
- Active clients and blocklist sizes are not summed because servers may overlap. Combined domain rankings are approximate.
- API latency is HTTP response time, not DNS lookup latency or proof that Unbound is healthy.
- Privacy settings and unavailable API endpoints can limit the results. Missing data is not treated as zero.
- Demo data is explicitly labelled, never treated as live data, and off by default. To explore the standalone demo, open `preview.html`.

## Pages and interactions

- **Overview:** combined and per-server metrics, traffic charts and health status, with drill-downs to query and domain details.
- **Domain activity and query logs:** allowed and blocked domains, query filters, historical records and independent server pagination.
- **Clients, network and DHCP:** client activity, devices, interfaces, gateways, routes and leases when exposed by Pi-hole.
- **DNS and upstreams:** upstream activity, query types, blocking status and DNS checks.
- **Lists and rules:** subscriptions, allow/deny rules, groups, clients and local DNS/CNAME records.
- **Historical data:** Pi-hole database statistics and local monitoring history.
- **System and health:** host and FTL metrics, database, cache, latency and diagnostics.
- **Infrastructure:** availability, DNS listener and recursion checks, Unbound stats from optional agents and incidents.
- **API explorer and logs:** curated read-only sources, with raw responses and diagnostic details where available.

Table search, filtering, CSV exports and drill-downs operate on loaded records; they do not export an entire Pi-hole database. The live toggle pauses browser updates, and background alerts can continue without an open browser.

## Monitoring and alerts

API reachability, DNS listener response, resolver health, DNSSEC and blocking state are separate observations. A successful individual DNS probe does not establish that all DNS traffic is working. Optional agents report host-origin DNS paths and native Unbound statistics; see the [agent guide](AGENT-SETUP.md) for permissions and socket configuration.

PiBoundHQ supports SMTP, HTTPS webhooks, ntfy and Discord notification destinations. Use the independent heartbeat and maintenance-window options where appropriate. Keep an independent monitoring service for outages of PiBoundHQ itself, its host or its network. See [the current monitoring notes](UPGRADE-4.2.0.md) and [historical infrastructure details](https://github.com/darkhstar-star/PiBoundHQ/blob/v4.2.0/UPGRADE-3.2.md).

## Maintenance, synchronization and access

Monitoring is read-only by default. An administrator may explicitly enable maintenance or additive configuration synchronization. Action availability also depends on each Pi-hole's permissions. Review all proposed changes and preserve separate log-deletion opt-in. See [installation and security](INSTALL.md) and the [maintenance guide](https://github.com/darkhstar-star/PiBoundHQ/blob/v4.2.0/UPGRADE-3.3.md).

The dashboard supports local administrator and viewer accounts, optional TOTP and recovery codes. Use a private LAN or encrypted access path, separate Pi-hole application passwords and protected persistent storage. Do not expose PiBoundHQ directly to the internet or share its backups, tokens or configuration files.

Pi-hole API availability varies by version and configuration. The API explorer is not an unrestricted proxy. The version-matched Pi-hole API documentation is available at `YOUR_PIHOLE_URL/api/docs`.

## Historical documentation

The [original reference](https://github.com/darkhstar-star/PiBoundHQ/blob/v4.2.0/REFERENCE.md) and older version-specific guides remain in the v4.2.0 release archive. They describe their respective historical versions and may contain superseded installation or authentication instructions. Use the current installation manual for new deployments.

- [Pi-hole API documentation](https://docs.pi-hole.net/api/)
- [TrueNAS Custom App installation](https://apps.truenas.com/managing-apps/installing-custom-apps/)
