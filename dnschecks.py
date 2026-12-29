"""Small, dependency-free DNS validation and timing checks; no browsing data."""
import socket
import struct
import secrets
import time
import ipaddress

def query(host, port, domain, qtype=1, cd=False, timeout=2):
    ident=secrets.randbits(16)
    qname=b''.join(bytes([len(part)])+part.encode('ascii') for part in domain.rstrip('.').split('.') if part)+b'\0'
    question=qname+struct.pack('!HH',qtype,1)
    # EDNS DO and AD request; CD allows checking the bogus test's reachability.
    packet=struct.pack('!6H',ident,0x0120|(0x10 if cd else 0),1,0,0,1)+question+b'\0'+struct.pack('!HHIH',41,1232,0x8000,0)
    started=time.monotonic()
    family=socket.AF_INET6 if ipaddress.ip_address(host).version==6 else socket.AF_INET
    try:
        with socket.socket(family,socket.SOCK_DGRAM) as sock:
            sock.settimeout(timeout);sock.connect((host,port));sock.send(packet);data=sock.recv(65535)
        def header(data):
            if len(data)<12+len(question):raise ValueError('Short DNS reply')
            rid,flags,qd,an,_,_=struct.unpack('!6H',data[:12])
            if rid!=ident or not flags&0x8000 or flags&0x7800 or qd!=1 or data[12:12+len(question)]!=question:raise ValueError('Invalid reply')
            return flags,an
        flags,an=header(data)
        if flags&0x200:
            with socket.socket(family,socket.SOCK_STREAM) as sock:
                sock.settimeout(timeout);sock.connect((host,port));sock.sendall(struct.pack('!H',len(packet))+packet)
                with sock.makefile('rb') as stream:
                    size=struct.unpack('!H',stream.read(2))[0];data=stream.read(size)
                    if len(data)!=size:raise ValueError('Truncated response')
            flags,an=header(data)
            if flags&0x200:raise ValueError('Truncated')
        return {'rcode':flags&15,'ad':bool(flags&0x20),'answers':an,'ms':round((time.monotonic()-started)*1000,2)}
    except (OSError,ValueError,struct.error):
        return None

def dnssec(host,port):
    positive=query(host,port,'.',2)
    if not positive or positive['rcode']!=0 or not positive['answers']:
        return {'status':'unknown','reason':'Signed root lookup unavailable'}
    negative=query(host,port,'dnssec-failed.org')
    bypass=query(host,port,'dnssec-failed.org',cd=True)
    if not negative or not bypass or bypass['rcode']!=0 or not bypass['answers']:
        return {'status':'unknown','reason':'Bogus test domain unavailable with CD'}
    if positive['ad'] and negative['rcode']==2:
        return {'status':'healthy','reason':'Signed root authenticated; bogus answer rejected'}
    return {'status':'failed','reason':'AD missing or bogus answer not rejected'}

def benchmark(host,port,count=5):
    timings=[]
    for _ in range(count):
        result=query(host,port,'.',2)
        if result and result['rcode']==0 and result['answers']:timings.append(result['ms'])
    timings.sort()
    def percentile(p):
        import math
        return timings[max(0,math.ceil(p*len(timings))-1)] if timings else None
    return {'samples':len(timings),'attempts':count,'p50':percentile(.5),'p95':percentile(.95),'p99':percentile(.99)}
