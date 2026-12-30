'use strict';
let infraData=null,infraSamples=[],infraBusy=false,agentBundle=null,agentFile=null,agentInitialized=false;
const iv=(v,s='')=>Number.isFinite(v)?v.toLocaleString(undefined,{maximumFractionDigits:1})+s:'—';
const it=v=>v?new Date(v*1000).toLocaleString():'—';
const ih=v=>escapeHTML(v);
const ipill=v=>'<span class="health-pill '+(['healthy','operational','resolved'].includes(v)?'good':['failed','critical','degraded','offline','open'].includes(v)?'bad':'unknown')+'">'+ih(v)+'</span>';
function nativeStatus(a,ok){
 if(!ok)return 'No fresh native statistics report';
 const labels={ok:'Native statistics available',disabled:'Native statistics disabled', 'missing-client':'unbound-control not found','permission-denied':'Unbound control permission denied',unreachable:'Unbound control socket unavailable',timeout:'Unbound control timed out','invalid-output':'No usable Unbound statistics returned','control-failed':'Unbound control failed'};
 return Object.hasOwn(labels,a.unbound_status)?labels[a.unbound_status]:(Object.keys(a.stats||{}).length?'Native statistics available':'Native statistics unavailable; check agent setup or upgrade the agent');
}
function infraTable(headers,rows){return rows.length?'<div class="infra-scroll"><table class="infra-data"><thead><tr>'+headers.map(h=>'<th>'+ih(h)+'</th>').join('')+'</tr></thead><tbody>'+rows.map(r=>'<tr>'+r.map(v=>'<td>'+v+'</td>').join('')+'</tr>').join('')+'</tbody></table></div>':'<div class="empty">No records available yet.</div>';}
async function infraRequest(path,payload){const r=await fetch('/api/advanced'+path,payload===undefined?{}:{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(payload)});const d=await r.json();if(!r.ok)throw Error(d.error||'Request failed');return d;}
function infraSettings(s){
 for(const [id,k] of [['infraEnabled','enabled'],['infraDNSSEC','dnssec'],['infraBenchmark','benchmark'],['infraEmail','advanced_email']])$(id).checked=s[k];
 for(const [id,k] of [['infraAge','list_age_hours'],['infraLatency','latency_ms'],['infraChange','change_percent'],['infraBackupHours','backup_hours'],['infraKind','webhook_kind'],['infraQuietStart','quiet_start'],['infraQuietEnd','quiet_end']])$(id).value=s[k]??'';
 $('infraWebhook').value='';$('infraWebhook').placeholder=s.has_webhook?'Saved · blank keeps existing URL':'https://…';$('infraClearWebhook').checked=false;$('infraMaintenance').value='';
 agentDefaults(!agentInitialized);agentInitialized=true;
 $('infraAgentRegistry').innerHTML=infraTable(['Agent ID','Source','Action'],(s.agents||[]).map(a=>[ih(a.id),a.source===null?'Stats only':'Pi-hole '+(a.source+1),'<button class="button" data-remove-agent="'+ih(a.id)+'">Remove</button>']));
 $('infraAgentRegistry').querySelectorAll('[data-remove-agent]').forEach(b=>b.onclick=async()=>{if(!confirm('Revoke this agent token?'))return;await infraAction('/agent',{id:b.dataset.removeAgent,remove:true},true);});
}
function renderInfraLists(){
 if(!infraData)return;
 const q=$('infraListFilter').value.toLowerCase(),rows=(infraData.lists||[]).filter(r=>[r.server,r.address,r.type,r.error].join(' ').toLowerCase().includes(q));
 $('infraLists').innerHTML=infraTable(['Server','List','Age (h)','Domains','Invalid','Change','Code'],rows.slice(0,200).map(r=>[ih(r.server),ih(r.error||r.address)+(r.enabled===false?' (disabled)':''),iv(r.age_hours),iv(r.count),iv(r.invalid),iv(r.change_percent,'%'),ih(({1:'1 · Updated',2:'2 · Unchanged / cached',3:'3 · Failed / cached',4:'4 · Failed / no cache'})[r.status_code]??r.status_code??'—')]))+(rows.length>200?'<p class="monitor-hint">Showing 200 of '+rows.length+'; filter to narrow results.</p>':'');
}
function renderInfrastructure(d){
 const stale=!d.updated||Date.now()/1000-d.updated>240, status=stale?'unknown':d.redundancy;
 const card=(title,value,note)=>'<article class="health-card"><h3>'+ih(title)+'</h3><div class="health-value">'+value+'</div><small>'+ih(note)+'</small></article>';
 $('infraHeadline').innerHTML=card('Redundancy',ipill(status),d.settings.enabled?'Based on agent paths and Pi-hole DNS listeners':'Monitoring disabled')+card('Active incidents',iv((d.incidents||[]).filter(x=>!x.closed).length),'Open operational incidents')+card('Agents',iv((d.agents||[]).filter(a=>a.fresh&&!stale).length)+' / '+iv(d.settings.agents.length),'Fresh reports')+card('Webhook',d.settings.has_webhook?ipill(d.webhook_ok?'healthy':'unknown'):'—','Last delivery evaluation');
 $('infraStamp').textContent='Last monitoring pass: '+it(d.updated)+(stale?' · waiting or stale':'')+(d.settings.maintenance_until>Date.now()/1000?' · Maintenance until '+it(d.settings.maintenance_until):'');
 $('infraPaths').innerHTML=infraTable(['Source','Expected resolver','Path status','Latency','Agent'],(d.expected||[]).map(e=>{const p=(d.paths||[]).find(p=>p.source===e.source&&p.target===e.target);return [ih(config[e.source]?.name||'Pi-hole '+(e.source+1)),ih(e.target),ipill(!stale&&p?p.status:'unknown'),iv(!stale&&p?p.ms:null,' ms'),ih(p?.agent||'—')]}));
 $('infraAgents').innerHTML=(d.agents||[]).map(a=>{const m=a.stats||{},ok=a.fresh&&!stale;return '<article class="health-card"><div class="health-card-head"><h3>'+ih(a.id)+'</h3>'+ipill(ok?'healthy':'offline')+'</div><small>'+ih(a.version||'Version unavailable')+' · '+it(a.received)+'</small><p class="monitor-hint">'+ih(nativeStatus(a,ok))+'</p><div class="health-value">'+iv(ok?a.cache_hit_percent:null,'%')+'</div><small>Interval cache hit rate · '+iv(ok?a.qps:null,' q/s')+'</small>'+infraTable(['Unbound metric','Value'],[['Lifetime cache hit',iv(ok?a.lifetime_cache_hit_percent:null,'%')],['Queries',iv(m['total.num.queries'])],['Cache misses',iv(m['total.num.cachemiss'])],['Recursive replies',iv(m['total.num.recursivereplies'])],['Recursive mean',iv(Number.isFinite(m['total.recursion.time.avg'])?m['total.recursion.time.avg']*1000:null,' ms')],['SERVFAIL',iv(m['num.answer.rcode.SERVFAIL'])],['DNSSEC bogus',iv(m['num.answer.bogus'])],['TCP queries',iv(m['num.query.tcp'])],['Expired answers',iv(m['total.num.expired'])],['Uptime',formatHoursMinutes(m['time.up'])],['Cache memory',iv(Number.isFinite(m['mem.cache.rrset'])&&Number.isFinite(m['mem.cache.message'])?(m['mem.cache.rrset']+m['mem.cache.message'])/1048576:null,' MiB')]])+'</article>'}).join('')||'<div class="empty">No monitoring agents configured.</div>';
 $('infraResolvers').innerHTML=(d.resolvers||[]).map(r=>'<article class="health-card"><h3>'+ih(r.target)+'</h3>'+ipill(stale?'unknown':r.dnssec.status)+'<small>'+ih(r.dnssec.reason)+'</small><div class="health-value">'+iv(r.benchmark.p95,' ms')+'</div><small>P95 · '+iv(r.benchmark.samples)+' / '+iv(r.benchmark.attempts)+' successful lookups</small><p>P50 '+iv(r.benchmark.p50,' ms')+' · P99 '+iv(r.benchmark.p99,' ms')+'</p></article>').join('')||'<div class="empty">Configure expected private upstream IPs in Connection settings.</div>';
 renderInfraLists();
 $('infraIncidents').innerHTML=infraTable(['Incident','Severity','Opened','Resolved','Action'],(d.incidents||[]).map(x=>[ih(x.label),ih(x.severity),it(x.opened),x.closed?it(x.closed):ipill('open'),x.acknowledged?'Acknowledged':'<button class="button" data-ack="'+x.id+'">Acknowledge</button>']));
 $('infraIncidents').querySelectorAll('[data-ack]').forEach(b=>b.onclick=()=>infraAction('/ack',{id:Number(b.dataset.ack)}));
 $('infraVersions').innerHTML=infraTable(['Server','Component','Installed','Remote reported','Status'],(d.versions||[]).map(r=>[ih(r.server),ih(r.component),ih(r.installed??'—'),ih(r.reported_remote??'—'),r.update_available===true?'Update reported':r.different?'Version differs':'—']))+infraTable(['Server','Query frequency','Rolling queries','Gravity age (h)','Blocked domains'],(d.performance||[]).map(r=>[ih(r.server),iv(r.frequency),iv(r.total),iv(r.gravity_age_hours),iv(r.gravity_domains)]));
 $('infraBackups').innerHTML=infraTable(['Snapshot','Created','Size','Action'],(d.backups||[]).map(b=>[ih(b.filename),it(b.created),iv(b.size/1024,' KiB'),'<button class="button" data-backup="'+ih(b.filename)+'">Download JSON</button>']));
 $('infraBackups').querySelectorAll('[data-backup]').forEach(b=>b.onclick=async()=>{try{const data=await infraRequest('/backup?name='+encodeURIComponent(b.dataset.backup));downloadLocal(b.dataset.backup,JSON.stringify(data,null,2),'application/json')}catch(e){$('infraStatus').textContent=e.message}});
}
async function loadInfrastructure(settings=false){
 if(infraBusy)return; if(demo){const now=Date.now()/1000;const sample={updated:now,redundancy:'degraded',settings:{enabled:true,agents:[{id:'sample-pi',source:0},{id:'sample-nas',source:1}],has_webhook:false},agents:[{id:'sample-pi',fresh:true,received:now,version:'Unbound (demo)',cache_hit_percent:86,qps:2.4,lifetime_cache_hit_percent:84,stats:{'total.num.queries':35000,'total.num.cachemiss':4900,'total.recursion.time.avg':.016,'num.answer.rcode.SERVFAIL':3,'time.up':86400}},{id:'sample-nas',fresh:true,received:now,version:'Unbound (demo)',cache_hit_percent:91,qps:3.2,lifetime_cache_hit_percent:89,stats:{'total.num.queries':42000,'total.num.cachemiss':4100,'total.recursion.time.avg':.011,'num.answer.rcode.SERVFAIL':1,'time.up':172800}}],expected:[0,1].flatMap(source=>['192.0.2.6#53','192.0.2.14#5335'].map(target=>({source,target}))),paths:[0,1].flatMap(source=>['192.0.2.6#53','192.0.2.14#5335'].map((target,i)=>({source,target,status:i?'failed':'healthy',ms:i?null:12,agent:source?'sample-nas':'sample-pi'}))),resolvers:[{target:'192.0.2.6#53',dnssec:{status:'healthy',reason:'Sample signed-root validation'},benchmark:{p50:12,p95:16,p99:16,samples:5,attempts:5}},{target:'192.0.2.14#5335',dnssec:{status:'unknown',reason:'Sample resolver unavailable'},benchmark:{samples:0,attempts:5}}],lists:[{server:'Sample Pi-hole',address:'https://example.test/blocklist.txt',type:'block',enabled:true,age_hours:6,count:150000,invalid:0,change_percent:1.2,status_code:1}],incidents:[{id:1,label:'Sample DNS path outage',severity:'warning',opened:now-120,closed:null,acknowledged:false}],versions:[],performance:[],backups:[]};infraData=sample;renderInfrastructure(sample);$('infraStamp').textContent='DEMO DATA · Illustrative values only. Live actions disabled.';return;}
 infraBusy=true;
 try{const d=await infraRequest('');infraData=d;renderInfrastructure(d);if(settings&&state.role!=='viewer')infraSettings(d.settings);}
 catch(e){$('infraStatus').textContent=e.message;}finally{infraBusy=false;}
}
async function infraAction(path,payload,settings=false){
 if(demo){$('infraStatus').textContent='Disable demo mode for live actions.';return;}
 try{const d=await infraRequest(path,payload);$('infraStatus').textContent=path==='/backup'?'Snapshot created'+(d.complete?'':' (partial; some sources unavailable)'):'Saved / completed.';await loadInfrastructure(settings);return d;}
 catch(e){$('infraStatus').textContent=e.message;}
}
function drawInfraHistory(){
 const key=$('infraMetric').value,groups=new Map();
 for(const r of infraSamples){const v=r.data[key];if(Number.isFinite(v)){if(!groups.has(r.key))groups.set(r.key,[]);groups.get(r.key).push([r.ts,v]);}}
 const all=[...groups.values()].flat();if(!all.length){$('infraChart').textContent='No samples for this metric.';return;}
 const min=Math.min(...all.map(x=>x[0])),max=Math.max(min+60,...all.map(x=>x[0])),high=Math.max(1,...all.map(x=>x[1]));const colors=['#27b7a4','#e49a68','#8b91ef','#ed78aa','#8eb765'];
 let svg='<svg viewBox="0 0 760 220" role="img" aria-label="Historical metric chart">';
 for(let i=0;i<5;i++){const y=180-i*40;svg+='<line x1="52" x2="745" y1="'+y+'" y2="'+y+'" stroke="currentColor" opacity=".12"/><text x="46" y="'+(y+4)+'" text-anchor="end" fill="currentColor" font-size="10">'+ih(compact(high*i/4))+'</text>';}
 for(let i=0;i<5;i++){const x=52+693*i/4;svg+='<text x="'+x+'" y="205" font-size="10" text-anchor="'+(i===0?'start':i===4?'end':'middle')+'" fill="currentColor">'+ih(new Date((min+(max-min)*i/4)*1000).toLocaleString(undefined,{month:'short',day:'numeric',hour:'2-digit',minute:'2-digit'}))+'</text>';}
 let i=0;for(const [name,pts] of groups){const col=colors[i++%colors.length];let path='',last=null;for(const [t,v] of pts){path+=(last===null||t-last>180?'M':'L')+(52+(t-min)/(max-min)*693).toFixed(1)+' '+(180-v/high*160).toFixed(1)+' ';last=t;}svg+='<path d="'+path+'" stroke="'+col+'" stroke-width="2" fill="none"/>';}svg+='</svg>';
 $('infraChart').innerHTML=svg+'<p class="monitor-hint">'+[...groups.keys()].map(ih).join(' · ')+'</p>';
}
function agentDefaults(force=false){
 const old=$('infraAgentSource').value; $('infraAgentSource').innerHTML=serverOptions()+'<option value=>Unbound stats only</option>'; $('infraAgentSource').value=old!==''&&Number(old)<serverChoices().length?old:(!agentInitialized&&serverChoices().length?'0':old===''?'':'0');const index=$('infraAgentSource').value,source=index===''?null:Number(index);
 for(const opt of Array.from($('infraAgentSource').options||[]))if(opt.value!=='')opt.textContent=config[Number(opt.value)]?.name||'Pi-hole '+(Number(opt.value)+1);
 if(force||!$('infraAgentUrl').value)$('infraAgentUrl').value=location.origin||'';
 if(force){$('infraAgentId').value=source===null?'unbound-stats':(config[source]?.name||'pi-hole-'+(source+1)).toLowerCase().replace(/[^a-z0-9_-]+/g,'-').slice(0,40);$('infraAgentTargets').value=source===null?'':((config[source]?.expected_upstreams?.length?config[source].expected_upstreams:(infraData?.expected||[]).filter(e=>e.source===source).map(e=>e.target))||[]).join(', ');}
}
function initInfrastructure(){
 initSync();renderWidgetEditor();
 $('infraRefresh').onclick=()=>infraAction('/refresh',{});
 $('infraListFilter').oninput=renderInfraLists;
 $('infraSettings').onsubmit=e=>{e.preventDefault();const p={enabled:$('infraEnabled').checked,dnssec:$('infraDNSSEC').checked,benchmark:$('infraBenchmark').checked,advanced_email:$('infraEmail').checked,list_age_hours:Number($('infraAge').value),latency_ms:Number($('infraLatency').value),change_percent:Number($('infraChange').value),backup_hours:Number($('infraBackupHours').value),webhook:$('infraWebhook').value,clear_webhook:$('infraClearWebhook').checked,webhook_kind:$('infraKind').value,quiet_start:$('infraQuietStart').value,quiet_end:$('infraQuietEnd').value};if($('infraMaintenance').value!=='')p.maintenance_minutes=Number($('infraMaintenance').value);infraAction('/settings',p,true);};
 $('infraAgentSource').onchange=()=>agentDefaults(true);
 $('infraAgentDownload').onclick=()=>{if(agentBundle){const bytes=Uint8Array.from(atob(agentBundle),c=>c.charCodeAt(0));downloadLocal(agentFile,bytes,'application/zip');}};
 $('infraAgentForm').onsubmit=async e=>{e.preventDefault();const id=$('infraAgentId').value.trim(),source=$('infraAgentSource').value===''?null:Number($('infraAgentSource').value);if((infraData?.settings?.agents||[]).some(a=>a.id===id)&&!confirm('Replace the token for '+id+'? Its existing agent will stop reporting until updated.'))return;agentBundle=null;$('infraAgentDownload').classList.add('hidden');$('infraAgentCommands').classList.add('hidden');$('infraAgentCreate').disabled=true;$('infraAgentToken').textContent='Preparing private installation ZIP…';try{const d=await infraAction('/agent',{id,source,bundle:true,dashboard_url:$('infraAgentUrl').value,targets:$('infraAgentTargets').value.split(',').map(x=>x.trim()).filter(Boolean),native_stats:$('infraAgentNative').checked,allow_private_http:$('infraAgentHttp').checked},true);if(!d?.bundle)throw Error($('infraStatus').textContent||'Could not create agent.');agentBundle=d.bundle;agentFile='twinhole-agent-'+id+'.zip';$('infraAgentToken').textContent='Ready! Download the ZIP and copy it to the selected host. Do not share it.';$('infraAgentDownload').classList.remove('hidden');$('infraAgentCommands').textContent='On Raspberry Pi / Linux (after copying ZIP to your home directory):\nmkdir -p ~/twinhole-agent && chmod 700 ~/twinhole-agent\nunzip ~/'+agentFile+' -d ~/twinhole-agent\ncd ~/twinhole-agent\nchmod 600 agent.json\npython3 agent.py agent.json --once\nsudo sh install-agent.sh\n\nFor TrueNAS, use the Docker steps in AGENT-START.txt instead.';$('infraAgentCommands').classList.remove('hidden');}catch(error){$('infraAgentToken').textContent=error.message;}finally{$('infraAgentCreate').disabled=false;}};
 $('infraBackup').onclick=()=>infraAction('/backup',{});
 $('infraTest').onclick=()=>infraAction('/test',{});
 $('infraHistory').onclick=async()=>{if(demo)return;try{const d=await infraRequest('/history?days='+$('infraDays').value);infraSamples=d.samples;drawInfraHistory();}catch(e){$('infraStatus').textContent=e.message}};
 $('infraMetric').onchange=drawInfraHistory;
 $('infraExport').onclick=()=>{if(!infraSamples.length)return;downloadLocal('twinhole-infrastructure.csv',['timestamp,key,metric,value',...infraSamples.flatMap(r=>Object.entries(r.data).map(([k,v])=>[r.ts,r.key,k,v].map(csvCell).join(',')))].join('\r\n'),'text/csv');};
 setInterval(()=>{if(page==='infrastructure'&&live&&!document.hidden)loadInfrastructure();},15000);
}
let syncPlan=null,syncDirection=null,syncTarget=null,syncBusy=false;
function syncBlockReason(plan){
 if(demo)return 'Demo mode: disable demo data to synchronize.';
 if(!plan)return 'Preview additions first.';
 if(!plan.writes_enabled)return 'Read-only mode: writes must be enabled in the PiBoundHQ deployment.';
 if(!plan.additions.length)return 'Nothing to add. The selected records are already present.';
 if(plan.additions.length>100)return 'More than 100 additions: apply is disabled by the safety limit.';
 return '';
}
function renderSyncPermission(){
 const el=$('syncPermission');if(!el)return;
 const allowed=state.writes_enabled===true&&!demo;
 el.innerHTML=demo?'Demo mode — no changes can be made.':allowed?'<strong>Write access enabled.</strong> Preview first, then confirm the additions. Existing records will not be overwritten.':state.writes_enabled===false?'<strong>Read-only mode — Apply is locked.</strong> Preview and export still work. To allow manual changes, edit the existing TrueNAS PiBoundHQ app YAML and set <code>TWINHOLE_ENABLE_WRITES: "1"</code> under its <code>environment:</code> block, then save. Keep the existing data volume.':'Checking synchronization permissions…';
 if(!allowed&&syncPlan)$('syncApply').disabled=true;
}
function initSync(){
 const reset=()=>{syncPlan=null;$('syncApply').disabled=true;$('syncExport').disabled=true;$('syncResult').textContent='';$('syncStatus').textContent='Preview additions first.';};
 $('syncSource').onchange=reset;$('syncTarget').onchange=reset;renderSyncPermission();
 $('syncPreview').onclick=async()=>{if(syncBusy)return;reset();if(demo){$('syncStatus').textContent='Disable demo mode.';return;}syncBusy=true;$('syncPreview').disabled=true;$('syncSource').disabled=true;$('syncTarget').disabled=true;$('syncStatus').textContent='Comparing Pi-hole configurations…';try{syncDirection=Number($('syncSource').value);syncTarget=Number($('syncTarget').value);if(syncDirection===syncTarget||serverChoices().length<2)throw Error('Select two distinct configured Pi-holes.');const r=await fetch('/api/sync/preview',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({source:syncDirection,target:syncTarget})});const d=await r.json();if(!r.ok)throw Error(d.error);syncPlan=d;$('syncResult').innerHTML='<p class="sync-summary">'+d.additions.length+' additions · '+d.conflicts.length+' conflicts left unchanged · '+d.target_only.length+' destination-only records kept</p>'+infraTable(['Category','Record to add','Details'],d.additions.slice(0,100).map(a=>[ih(a.category),ih(a.record.domain||a.record.address||a.record.name||a.record.client||a.record.ip||'Record'),ih([a.record.type,a.record.kind,a.record.enabled===false?'disabled':'enabled',a.record.comment,(a.record.group_names||[]).length?'Groups: '+a.record.group_names.join(', '):''].filter(Boolean).join(' · '))]))+'<p>Manual review: '+ih(d.manual_review.join(', ')||'none')+'</p>';$('syncExport').disabled=false;const reason=syncBlockReason(d);$('syncApply').disabled=!!reason;$('syncStatus').textContent=reason||'Preview ready. Review the additions, then select Apply additions.';}catch(e){$('syncStatus').textContent=e.message;}finally{syncBusy=false;$('syncPreview').disabled=false;$('syncSource').disabled=false;$('syncTarget').disabled=false;}};
 $('syncExport').onclick=()=>{if(syncPlan)downloadLocal('twinhole-sync-plan.json',JSON.stringify(syncPlan,null,2),'application/json');};
 $('syncApply').onclick=async()=>{if(syncBusy||syncBlockReason(syncPlan)||!confirm('Add '+syncPlan.additions.length+' records to the destination Pi-hole? A configuration snapshot is created first. Existing entries are not overwritten.'))return;const payload={source:syncDirection,target:syncTarget,digest:syncPlan.digest,confirm:'ADD'};reset();syncBusy=true;$('syncPreview').disabled=true;$('syncSource').disabled=true;$('syncTarget').disabled=true;$('syncStatus').textContent='Applying additions…';try{const r=await fetch('/api/sync/apply',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(payload)});const d=await r.json();if(!r.ok)throw Error(d.error);$('syncStatus').textContent='Applied '+d.applied+' additions; '+d.remaining+' remaining. '+(d.error||'Preview again to confirm.');}catch(e){$('syncStatus').textContent=e.message;}finally{syncBusy=false;$('syncPreview').disabled=false;$('syncSource').disabled=false;$('syncTarget').disabled=false;}};
}
const widgetDefs=[['metrics','Summary metrics'],['infraOverview','Infrastructure status'],['quickHealth','Network health'],['.middle-grid','Traffic & blocking charts'],['.section-heading|.server-grid','Pi-hole cards'],['.bottom-grid','Top domains']];
function widgetNodes(key){return key.split('|').map(k=>k.startsWith('.')?document.querySelector(k):$(k)).filter(Boolean);}
function widgetConfig(){
 try{const saved=JSON.parse(readPreference('widgetLayout','null'));if(Array.isArray(saved)&&saved.length===widgetDefs.length&&new Set(saved.map(s=>s.key)).size===widgetDefs.length&&saved.every(s=>widgetDefs.some(d=>d[0]===s.key)))return saved;}catch{}
 return widgetDefs.map(d=>({key:d[0],show:true}));
}
function restoreWidgetOrder(){for(const [key] of widgetDefs)for(const n of widgetNodes(key))$('dashboard').insertBefore(n,$('overviewFootnote'));}
function applyCustomWidgets(){for(const item of widgetConfig())for(const n of widgetNodes(item.key)){$('dashboard').insertBefore(n,$('overviewFootnote'));n.classList.toggle('hidden',!item.show||(item.key==='infraOverview'&&(!state.infrastructure?.updated||demo)));}}
function renderWidgetEditor(){
 const editor=$('widgetEditor');if(!editor)return;const items=widgetConfig();
 editor.innerHTML='<p class="monitor-hint">Custom layout: drag widgets into order or use arrows. Uncheck widgets to hide them.</p>'+items.map((item,i)=>'<div class="widget-row" draggable="true" data-widget-index="'+i+'"><span>⠿</span><label class="check"><input type="checkbox" data-widget-check="'+i+'" '+(item.show?'checked':'')+'>'+ih(widgetDefs.find(d=>d[0]===item.key)[1])+'</label><button class="button" type="button" data-widget-up="'+i+'" '+(i===0?'disabled':'')+' aria-label="Move up">↑</button><button class="button" type="button" data-widget-down="'+i+'" '+(i===items.length-1?'disabled':'')+' aria-label="Move down">↓</button></div>').join('');
 const save=()=>{writePreference('widgetLayout',JSON.stringify(items));renderWidgetEditor();if(overviewLayout==='custom')applyPage();};
 const move=(from,to)=>{if(from===to||from<0||to<0||from>=items.length||to>=items.length)return;items.splice(to,0,items.splice(from,1)[0]);save();};
 editor.querySelectorAll('[data-widget-check]').forEach(n=>n.onchange=()=>{items[Number(n.dataset.widgetCheck)].show=n.checked;save();});
 editor.querySelectorAll('[data-widget-up]').forEach(n=>n.onclick=()=>move(Number(n.dataset.widgetUp),Number(n.dataset.widgetUp)-1));
 editor.querySelectorAll('[data-widget-down]').forEach(n=>n.onclick=()=>move(Number(n.dataset.widgetDown),Number(n.dataset.widgetDown)+1));
 editor.querySelectorAll('[data-widget-index]').forEach(n=>{n.ondragstart=e=>e.dataTransfer.setData('text/plain',n.dataset.widgetIndex);n.ondragover=e=>e.preventDefault();n.ondrop=e=>{e.preventDefault();move(Number(e.dataTransfer.getData('text/plain')),Number(n.dataset.widgetIndex));};});
}
