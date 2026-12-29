"""Conservative one-way additive configuration sync with a fresh preview digest."""
import hashlib,json
from urllib.parse import quote

CATEGORIES=('groups','lists','domains','clients','local_dns','local_cname')
IDENT={'groups':('name',),'lists':('address','type'),'domains':('domain','type','kind'),'clients':('client',)}
def identity(row,category):
    fields=IDENT[category]
    if any(not isinstance(row.get(f),str) or not row[f] for f in fields):raise ValueError('Unsupported record schema: '+category)
    return tuple(row[k] for k in fields)
def normalize(payload,category,group_ids):
    result={}
    for row in payload[category]:
        key=identity(row,category)
        record={k:row[k] for k in IDENT[category]}
        for k in ('enabled','comment'):
            if k in row:record[k]=row[k]
        if category!='groups':
            groups=row.get('groups')
            if not isinstance(groups,list) or any(g not in group_ids for g in groups):raise ValueError('Group assignments unavailable: '+category)
            record['group_names']=sorted(group_ids[g] for g in groups)
        if key in result:raise ValueError('Duplicate record: '+category)
        result[key]=record
    return result
def fetch(client):
    result={}
    for name in CATEGORIES:
        raw=client.resource(name,{})['data']
        if name in IDENT:
            if not isinstance(raw.get(name),list) or len(raw[name])>10000:raise ValueError('Unsupported or excessive '+name+' records')
            result[name]=raw[name]
        else:
            field='hosts' if name=='local_dns' else 'cnameRecords'
            value=raw.get('config',{}).get('dns',{}).get(field)
            result[name]=sorted(value,key=lambda x:json.dumps(x,sort_keys=True)) if isinstance(value,list) else None
    return result
def group_ids(data):
    ids={r['id']:r['name'] for r in data['groups'] if isinstance(r.get('id'),int) and isinstance(r.get('name'),str)}
    if len(ids)!=len(data['groups']):raise ValueError('Unsupported group schema')
    return ids
def plan(source,target):
    left,right=fetch(source),fetch(target)
    ids_l,ids_r=group_ids(left),group_ids(right)
    additions=[];conflicts=[];extras=[]
    for category in IDENT:
        a,b=normalize(left,category,ids_l),normalize(right,category,ids_r)
        for key in sorted(a.keys()-b.keys()):additions.append({'category':category,'record':a[key]})
        for key in sorted(a.keys()&b.keys()):
            if a[key]!=b[key]:conflicts.append({'category':category,'source':a[key],'target':b[key]})
        for key in sorted(b.keys()-a.keys()):extras.append({'category':category,'record':b[key]})
    manual=[name for name in ('local_dns','local_cname') if left[name] is None or right[name] is None or left[name]!=right[name]]
    result={'source':source.config['url'],'target':target.config['url'],'additions':additions,'conflicts':conflicts,'target_only':extras,'manual_review':manual}
    result['digest']=hashlib.sha256(json.dumps(result,sort_keys=True,separators=(',',':')).encode()).hexdigest()
    return result
def apply(source,target,expected_digest,backup):
    p=plan(source,target)
    if p['digest']!=expected_digest:raise ValueError('Configuration changed. Preview again.')
    if len(p['additions'])>100:raise ValueError('More than 100 additions; review manually.')
    if not p['additions']:return {'applied':0,'remaining':0}
    snap=backup()
    if not snap['complete']:raise ValueError('Complete configuration backup required before changes.')
    done=0
    try:
        # Never deletes or overwrites; add groups first then remap IDs by name.
        for item in p['additions']:
            category=item['category'];record=dict(item['record']);names=record.pop('group_names',None)
            if category!='groups':
                groups=target.get('groups')['groups'];mapping={r['name']:r['id'] for r in groups}
                record['groups']=[mapping[n] for n in names]
            if category=='domains':
                kind=record.pop('kind');typ=record.pop('type')
                if kind not in ('exact','regex') or typ not in ('allow','deny'):raise ValueError('Unsupported domain rule type')
                path='domains/'+typ+'/'+kind
            else:path=category
            target.create_record(path,record)
            done+=1
    except Exception:
        return {'applied':done,'remaining':len(p['additions'])-done,'error':'Pi-hole rejected or interrupted an addition. Re-preview before retrying. No rollback attempted.','backup':snap['filename']}
    return {'applied':done,'remaining':0,'backup':snap['filename']}
