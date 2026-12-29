"""Curated read-only API surface. Never proxy arbitrary paths or auth/config secrets."""
RESOURCES = {
 'queries': ('Query log', 'queries', 'queries', 'activity'),
 'suggestions': ('Query filter suggestions', 'queries/suggestions', None, 'activity'),
 'top_clients': ('Top clients', 'stats/top_clients', 'clients', 'clients'),
 'blocked_clients': ('Top blocked clients', 'stats/top_clients?blocked=true', 'clients', 'clients'),
 'recent_blocked': ('Recently blocked domains', 'stats/recent_blocked', 'blocked', 'activity'),
 'query_types': ('DNS query types', 'stats/query_types', None, 'dns'),
 'configured_upstreams': ('Configured upstreams', 'config/dns/upstreams', None, 'dns'),
 'upstreams': ('Upstream resolvers', 'stats/upstreams', 'upstreams', 'dns'),
 'summary': ('Full summary', 'stats/summary', None, 'activity'),
 'top_allowed': ('Top allowed domains', 'stats/top_domains?blocked=false', 'domains', 'domains'),
 'top_blocked': ('Top blocked domains', 'stats/top_domains?blocked=true', 'domains', 'domains'),
 'history': ('Traffic history', 'history', 'history', 'history'),
 'client_history': ('Client activity history', 'history/clients', None, 'history'),
 'db_summary': ('Historical summary', 'stats/database/summary', None, 'history'),
 'db_history': ('Historical traffic', 'history/database', 'history', 'history'),
 'db_clients_history': ('Historical client activity', 'history/database/clients', None, 'history'),
 'db_top_clients': ('Historical top clients', 'stats/database/top_clients', 'clients', 'history'),
 'db_top_domains': ('Historical top domains', 'stats/database/top_domains', 'domains', 'history'),
 'db_upstreams': ('Historical upstreams', 'stats/database/upstreams', 'upstreams', 'history'),
 'db_query_types': ('Historical query types', 'stats/database/query_types', None, 'history'),
 'devices': ('Network devices', 'network/devices', 'devices', 'network'),
 'gateway': ('Gateway', 'network/gateway', None, 'network'),
 'interfaces': ('Network interfaces', 'network/interfaces', None, 'network'),
 'routes': ('Network routes', 'network/routes', None, 'network'),
 'leases': ('DHCP leases', 'dhcp/leases', 'leases', 'network'),
 'lists': ('Subscribed lists', 'lists', 'lists', 'rules'),
 'domains': ('Allow and deny rules', 'domains', 'domains', 'rules'),
 'groups': ('Groups', 'groups', 'groups', 'rules'),
 'clients': ('Configured clients', 'clients', 'clients', 'rules'),
 'local_dns': ('Local DNS records', 'config/dns/hosts', None, 'rules'),
 'local_cname': ('Local CNAME records', 'config/dns/cnameRecords', None, 'rules'),
 'blocking': ('Blocking state and timer', 'dns/blocking', None, 'dns'),
 'system': ('System resources', 'info/system', None, 'system'),
 'host': ('Host information', 'info/host', None, 'system'),
 'sensors': ('Temperature sensors', 'info/sensors', None, 'system'),
 'version': ('Component versions', 'info/version', None, 'system'),
 'ftl': ('FTL process', 'info/ftl', None, 'system'),
 'database': ('Database information', 'info/database', None, 'system'),
 'metrics': ('DNS cache and operational metrics', 'info/metrics', None, 'system'),
 'messages': ('Diagnostic messages', 'info/messages', 'messages', 'system'),
 'padd': ('PADD complete summary', 'padd?full=true', None, 'system'),
 'log_ftl': ('FTL log', 'logs/ftl', 'log', 'logs'),
 'log_dnsmasq': ('DNS log', 'logs/dnsmasq', 'log', 'logs'),
 'log_webserver': ('Web server log', 'logs/webserver', 'log', 'logs'),
 'endpoints': ('Server API capabilities', 'endpoints', None, 'system'),
 'search': ('Domain list lookup', 'search', None, 'domains'),
}

NUMERIC = {'from', 'until', 'start', 'length', 'count', 'N', 'max_devices', 'max_addresses', 'nextID', 'cursor'}
BOOLEANS = {'disk', 'blocked', 'partial'}
QUERY_FILTERS = {'domain', 'client_ip', 'client_name', 'upstream', 'type', 'status', 'reply', 'dnssec'}


def build_path(resource, params):
    from urllib.parse import urlencode, quote
    import math
    if resource not in RESOURCES:
        raise ValueError('Unknown data source.')
    path = RESOURCES[resource][1]
    allowed = set()
    if resource == 'queries':
        allowed = QUERY_FILTERS | {'from', 'until', 'start', 'length', 'disk', 'cursor'}
    elif resource.startswith('db_'):
        allowed = {'from', 'until', 'count', 'blocked', 'N'}
    elif resource in ('top_clients', 'blocked_clients', 'top_allowed', 'top_blocked', 'recent_blocked'):
        allowed = {'count'}
    elif resource in ('history', 'client_history'):
        allowed = {'from', 'until', 'N'}
    elif resource == 'devices':
        allowed = {'max_devices', 'max_addresses'}
    elif resource.startswith('log_'):
        allowed = {'nextID'}
    elif resource == 'search':
        allowed = {'domain', 'N', 'partial'}
    result = {}
    for key, value in params.items():
        if key in ('server', 'resource'):
            continue
        if key not in allowed:
            raise ValueError('Unsupported filter: ' + key)
        if key in NUMERIC:
            number = float(value)
            if not math.isfinite(number) or number < 0:
                raise ValueError('Invalid numeric filter.')
            maximum = {'length':200, 'count':100, 'N':100, 'max_devices':500, 'max_addresses':20, 'start':1000000}.get(key, 4102444800)
            if key in ('length','count','N','max_devices','max_addresses') and number < 1:
                raise ValueError('Result limits must be at least one.')
            if number > maximum:
                raise ValueError('Filter exceeds the allowed limit.')
            result[key] = str(int(number)) if key not in ('from', 'until') else str(number)
        elif key in BOOLEANS:
            if str(value) not in ('true', 'false'):
                raise ValueError('Invalid boolean filter.')
            result[key] = str(value)
        else:
            if len(str(value)) > 253 or any(ord(c)<32 for c in str(value)):
                raise ValueError('Filter is too long or invalid.')
            result[key] = str(value)
    if resource == 'search':
        domain = result.pop('domain', '').strip()
        if not domain or any(c in domain for c in '/?#\\'):
            raise ValueError('Enter a domain name to look up.')
        path += '/' + quote(domain, safe='')
        result.setdefault('N', '50')
    if resource == 'queries':
        result.setdefault('length', '50')
        result.setdefault('start', '0')
    if resource.startswith('db_'):
        if 'from' not in result or 'until' not in result:
            raise ValueError('Select a historical date range.')
    if 'from' in result and 'until' in result:
        if float(result['from']) >= float(result['until']):
            raise ValueError('The end must be after the start.')
        if float(result['until'])-float(result['from']) > 31*86400:
            raise ValueError('Request at most 31 days per historical query.')
    if resource in ('top_clients','blocked_clients','top_allowed','top_blocked','recent_blocked'):
        result.setdefault('count','100')
    if resource == 'devices':
        result.setdefault('max_devices','500')
        result.setdefault('max_addresses','10')
    query = urlencode(result)
    return path + (('&' if '?' in path else '?') + query if query else '')


def redact(value):
    """Never expose secrets, including accidental nested fields in future API versions."""
    secret = ('password','pwhash','secret','token','csrf','sid','totp','privatekey','private_key')
    if isinstance(value,dict):
        return {k: ('[redacted]' if any(s in k.lower() for s in secret) else redact(v)) for k,v in value.items()}
    if isinstance(value,list):
        return [redact(v) for v in value]
    return value
