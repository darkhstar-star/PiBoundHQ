#!/usr/bin/env python3
"""PiBoundHQ push monitor. Runs fixed read-only checks from the DNS host.
Configure locally; the dashboard never sends commands to this agent."""
import argparse, json, os, subprocess, time, sys, ipaddress, math
from urllib.request import Request, build_opener, ProxyHandler, HTTPRedirectHandler
from urllib.parse import urlsplit
from dnschecks import query

METRICS=('total.num.queries','total.num.cachehits','total.num.cachemiss','total.num.recursivereplies','total.num.expired','total.recursion.time.avg','total.recursion.time.median','num.answer.rcode.SERVFAIL','num.answer.bogus','num.answer.secure','num.query.tcp','num.query.tcpout','mem.cache.rrset','mem.cache.message','time.up')
class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self,*a,**k):return None
def command(argv):
    return subprocess.run(argv,check=True,capture_output=True,text=True,timeout=10).stdout
# Fixed diagnostic codes only; never upload raw stderr, filenames or credentials.
UNBOUND_MESSAGES={
    'ok':'Native statistics available.',
    'disabled':'Native statistics are disabled in agent.json.',
    'missing-client':'unbound-control was not found.',
    'permission-denied':'Control access denied; check socket/key ownership and groups.',
    'unreachable':'Control socket unavailable; check the mount and enable remote control.',
    'timeout':'unbound-control timed out.',
    'invalid-output':'No usable native statistics returned.',
    'control-failed':'unbound-control failed; test it as the agent user.',
}
def control_prefix(c):
    prefix=c.get('unbound_control',[])
    docker_config=os.environ.get('TWINHOLE_UNBOUND_CONTROL_CONFIG')
    if prefix==['unbound-control'] and docker_config:
        return prefix+['-c',docker_config]
    return prefix

def collect_unbound(c):
    prefix=control_prefix(c)
    if not prefix:return {},None,'disabled'
    stats={};version=None
    try:
        for line in command(prefix+['stats_noreset']).splitlines():
            k,sep,v=line.partition('=')
            if sep and k in METRICS:
                try:value=float(v)
                except ValueError:continue
                if math.isfinite(value) and value>=0:stats[k]=value
    except FileNotFoundError:return {},None,'missing-client'
    except PermissionError:return {},None,'permission-denied'
    except subprocess.TimeoutExpired:return {},None,'timeout'
    except subprocess.CalledProcessError as e:
        error=(e.stderr or '').lower()
        if 'permission denied' in error:return {},None,'permission-denied'
        if any(x in error for x in ('no such file','connection refused','control-enable','could not connect','not enabled')):
            return {},None,'unreachable'
        return {},None,'control-failed'
    except (OSError,ValueError,TypeError,subprocess.SubprocessError):return {},None,'control-failed'
    if 'total.num.queries' not in stats:return {},None,'invalid-output'
    try:
        version=next((x for x in command(prefix+['status']).splitlines() if 'version' in x.lower()),None)
    except (OSError,ValueError,TypeError,subprocess.SubprocessError):pass
    return stats,version,'ok'

def collect(c):
    stats,version,unbound_status=collect_unbound(c)
    paths=[]
    for target in c.get('targets',[])[:20]:
        host,sep,port=target.rpartition('#')
        if not sep:host,port=target,'53'
        host=str(ipaddress.ip_address(host.strip('[]')));port=int(port)
        result=query(host,port,'.',2)
        good=result and result['rcode']==0 and result['answers']>0
        paths.append({'target':target,'status':'healthy' if good else 'failed','ms':result['ms'] if good else None})
    return {'stats':stats,'version':version,'paths':paths,'unbound_status':unbound_status}
def main():
    p=argparse.ArgumentParser();p.add_argument('config');p.add_argument('--once',action='store_true');p.add_argument('--check-unbound',action='store_true');args=p.parse_args()
    with open(args.config) as f:c=json.load(f)
    if args.check_unbound:
        stats,version,status=collect_unbound(c)
        print(UNBOUND_MESSAGES[status])
        if status=='ok':print(json.dumps(stats,indent=2))
        return 0 if status=='ok' else 1
    token=c['token'];url=c['url'].rstrip('/');u=urlsplit(url)
    if u.scheme!='https' and not (u.scheme=='http' and c.get('allow_private_http') is True):raise SystemExit('Use HTTPS or explicitly allow private HTTP.')
    if u.username or u.password or u.query or u.fragment:raise SystemExit('Invalid dashboard URL.')
    interval=max(15,min(60,int(c.get('interval',30))))
    while True:
        try:
            report=collect(c)
            status=report['unbound_status']
            if status not in ('ok','disabled'):print('Unbound: '+UNBOUND_MESSAGES[status],file=sys.stderr,flush=True)
            req=Request(url+'/api/agent/report',data=json.dumps(report,allow_nan=False).encode(),headers={'Content-Type':'application/json','X-Agent-ID':c['id'],'Authorization':'Bearer '+token})
            with build_opener(ProxyHandler({}),NoRedirect()).open(req,timeout=12) as r:
                if not 200<=r.status<300:raise RuntimeError('Report rejected')
            print('Report accepted',flush=True)
        except Exception as e:
            print('Report failed: '+type(e).__name__,file=sys.stderr,flush=True)
            if args.once:return 1
        if args.once:return 0
        time.sleep(interval)
if __name__=='__main__':sys.exit(main())
