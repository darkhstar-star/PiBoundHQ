"""Generate a private, ready-to-run monitoring agent bundle."""
import base64, io, ipaddress, json, zipfile
from pathlib import Path
from urllib.parse import urlsplit
from advanced import safe_endpoint, key_for

ROOT=Path(__file__).parent

def validate_bundle(p,defaults):
    url=str(p.get('dashboard_url','')).strip().rstrip('/')
    parsed=urlsplit(url)
    if parsed.scheme not in ('http','https') or not parsed.hostname or parsed.username or parsed.password or parsed.query or parsed.fragment:
        raise ValueError('Enter the PiBoundHQ URL (HTTP or HTTPS), without credentials or query parameters.')
    _=parsed.port
    allow=p.get('allow_private_http') is True
    if parsed.scheme=='http' and not allow:
        raise ValueError('Use HTTPS, or explicitly allow HTTP on your trusted LAN.')
    raw=p.get('targets',defaults)
    if not isinstance(raw,list) or len(raw)>20:raise ValueError('Enter up to 20 private DNS IP#port targets.')
    targets=list(dict.fromkeys(key_for(safe_endpoint(x)) for x in raw))
    if p.get('source') is not None and not targets:raise ValueError('Enter at least one upstream for path monitoring.')
    return {'url':url,'targets':targets,'allow_private_http':allow,'unbound_control':['unbound-control'] if p.get('native_stats') is True else [],'interval':30}

def bundle(config,ident,token):
    cfg=dict(config,id=ident,token=token)
    out=io.BytesIO()
    with zipfile.ZipFile(out,'w',zipfile.ZIP_DEFLATED) as z:
        for name in ('agent.py','dnschecks.py','install-agent.sh','AGENT-START.txt','Dockerfile.agent','unbound-client.conf','LICENSE'):
            z.writestr(name,(ROOT/name).read_bytes())
        z.writestr('.dockerignore','agent.json\nagent-*.json\n*.zip\n.env*\n')
        info=zipfile.ZipInfo('agent.json');info.external_attr=0o600<<16
        z.writestr(info,json.dumps(cfg,indent=2))
    return base64.b64encode(out.getvalue()).decode('ascii')
