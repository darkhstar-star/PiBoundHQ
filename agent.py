#!/usr/bin/env python3
"""TwinHole push monitor. Runs fixed read-only checks from the DNS host.
Configure locally; the dashboard never sends commands to this agent."""
import argparse, json, os, subprocess, time, sys, ipaddress
from urllib.request import Request, build_opener, ProxyHandler, HTTPRedirectHandler
from urllib.parse import urlsplit
from dnschecks import query

METRICS=('total.num.queries','total.num.cachehits','total.num.cachemiss','total.num.recursivereplies','total.num.expired','total.recursion.time.avg','total.recursion.time.median','num.answer.rcode.SERVFAIL','num.answer.bogus','num.answer.secure','num.query.tcp','num.query.tcpout','mem.cache.rrset','mem.cache.message','time.up')
class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self,*a,**k):return None
def command(argv):
    return subprocess.run(argv,check=True,capture_output=True,text=True,timeout=10).stdout
def collect(c):
    stats={};version=None
    # Operator-configured argv may include a local Docker exec prefix. No shell.
    prefix=c.get('unbound_control',[])
    if prefix:
        try:
            for line in command(prefix+['stats_noreset']).splitlines():
                k,sep,v=line.partition('=')
                if sep and k in METRICS:stats[k]=float(v)
        except (OSError,ValueError,subprocess.SubprocessError):pass
        try:
            version=next((x for x in command(prefix+['status']).splitlines() if 'version' in x.lower()),None)
        except (OSError,subprocess.SubprocessError):pass
    paths=[]
    for target in c.get('targets',[])[:20]:
        host,sep,port=target.rpartition('#')
        if not sep:host,port=target,'53'
        host=str(ipaddress.ip_address(host.strip('[]')));port=int(port)
        result=query(host,port,'.',2)
        good=result and result['rcode']==0 and result['answers']>0
        paths.append({'target':target,'status':'healthy' if good else 'failed','ms':result['ms'] if good else None})
    return {'stats':stats,'version':version,'paths':paths}
def main():
    p=argparse.ArgumentParser();p.add_argument('config');p.add_argument('--once',action='store_true');args=p.parse_args()
    with open(args.config) as f:c=json.load(f)
    token=c['token'];url=c['url'].rstrip('/');u=urlsplit(url)
    if u.scheme!='https' and not (u.scheme=='http' and c.get('allow_private_http') is True):raise SystemExit('Use HTTPS or explicitly allow private HTTP.')
    if u.username or u.password or u.query or u.fragment:raise SystemExit('Invalid dashboard URL.')
    interval=max(15,min(60,int(c.get('interval',30))))
    while True:
        try:
            req=Request(url+'/api/agent/report',data=json.dumps(collect(c),allow_nan=False).encode(),headers={'Content-Type':'application/json','X-Agent-ID':c['id'],'Authorization':'Bearer '+token})
            with build_opener(ProxyHandler({}),NoRedirect()).open(req,timeout=12) as r:
                if not 200<=r.status<300:raise RuntimeError('Report rejected')
            print('Report accepted',flush=True)
        except Exception as e:
            print('Report failed: '+type(e).__name__,file=sys.stderr,flush=True)
            if args.once:return 1
        if args.once:return 0
        time.sleep(interval)
if __name__=='__main__':sys.exit(main())
