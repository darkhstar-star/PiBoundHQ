'use strict';
let monitorState={servers:[],events:[],updated:null}, archiveState=null, comparisonState=null, monitorBusy=false, historyBusy=false, monitorError='';
const fmtTime=t=>t?new Date(t*1000).toLocaleString():'—';
const pct=v=>Number.isFinite(v)?(v*100).toFixed(1)+'%':'—';
const fmt=(v,suffix='')=>Number.isFinite(v)?num(v)+suffix:'—';
const relative=t=>t?Math.max(0,Math.round(Date.now()/1000-t))+'s ago':'Not checked';
const statusClass=s=>['healthy','enabled','online'].includes(s)?'good':['failed','offline','disabled'].includes(s)?'bad':'unknown';
const statusPill=s=>'<span class="health-pill '+statusClass(s)+'"><i></i>'+escapeHTML(s)+'</span>';
function monitorData(){
 if(!demo)return monitorState;
 return {updated:Date.now()/1000,events:[],servers:demoState().servers.map((s,i)=>({name:s.name,url:s.url,config_status:'sample data',rows:[0,1].map(j=>({host:'192.0.2.'+(j+6),port:j?5335:53,configured:true,queries:j===i?520:0,name:'Example resolver',health:{status:'healthy',latency_ms:13+j*3,checked_at:Date.now()/1000}})),version:null,system:null}))};
}
function resolverName(r){return (r.host.includes(':')?'['+r.host+']':r.host)+'#'+r.port;}
function monitorHealth(s){
 const age=s?.checked_at||s?.data_at;
 return !s?'unknown':!demo&&age&&Date.now()/1000-age>60?'unknown':s.online?'online':'offline';
}
function probeStatus(r){
 const h=r?.health;
 return !h||!demo&&Date.now()/1000-h.checked_at>90?'unknown':h.status;
}
function renderMonitor(){
 const m=monitorData(), liveServers=data().servers||[], rows=new Map();
 for(const s of m.servers||[])for(const r of s.rows||[])rows.set(resolverName(r),r);
 const cards=liveServers.map(s=>'<article class="health-card"><div class="health-card-head"><span class="health-symbol">▤</span>'+statusPill(monitorHealth(s))+'</div><h3>'+escapeHTML(s.name)+'</h3><span class="health-address">'+escapeHTML(s.url)+'</span><div class="health-value">'+fmt(s.online?s.latency_ms:null,' ms')+'</div><small>Pi-hole API latency</small></article>');
 for(const s of m.servers||[]){const d=s.direct_dns;if(d)cards.push('<article class="health-card"><div class="health-card-head"><span class="health-symbol">⇄</span>'+statusPill(probeStatus(d))+'</div><h3>'+escapeHTML(s.name)+' DNS</h3><span class="health-address">'+escapeHTML(resolverName(d))+'</span><div class="health-value">'+fmt(probeStatus(d)==='healthy'?d.health.latency_ms:null,' ms')+'</div><small>Direct Pi-hole DNS check</small></article>');}
 for(const [name,r] of rows)cards.push('<article class="health-card"><div class="health-card-head"><span class="health-symbol">⇄</span>'+statusPill(probeStatus(r))+'</div><h3>DNS resolver</h3><span class="health-address">'+escapeHTML(name)+'</span><div class="health-value">'+fmt(probeStatus(r)==='healthy'?r.health.latency_ms:null,' ms')+'</div><small>DNS check from TwinHole</small></article>');
 $('healthSummary').innerHTML=(monitorError?'<p class="data-error">'+escapeHTML(monitorError)+'</p>':'')+(cards.join('')||'<div class="empty">Health checks will appear after connecting your Pi-holes. Upstream discovery runs every 30 seconds.</div>');
 if(page!=='monitor'&&page!=='events')return;
 $('monitorStamp').textContent=demo?'Sample data':monitorError||(!m.updated?'Waiting for checks':'Last check '+relative(m.updated));
 if(page==='events'){renderEvents(m);return;}
 const servers=m.servers||[];
 let svg='<svg viewBox="0 0 760 260" role="img" aria-label="Pi-hole to upstream resolver configuration"><text x="16" y="23" class="topology-label">PI-HOLE SERVERS</text><text x="500" y="23" class="topology-label">DNS RESOLVERS</text>';
 const pairs=[...rows.entries()].slice(0,8), height=Math.max(222,pairs.length*58+52,servers.length*94+35);
 svg=svg.replace('760 260','760 '+height);
 const sy=i=>64+i*94, ry=i=>44+i*58;
 servers.forEach((s,i)=>{for(const r of s.rows||[]){const index=pairs.findIndex(([k])=>k===resolverName(r));if(index<0)continue;const line=r.configured===true?'confirmed':r.expected===true||r.last_configured===true?'expected':'observed';svg+='<path d="M265 '+(sy(i)+25)+' C360 '+(sy(i)+25)+' 410 '+(ry(index)+22)+' 500 '+(ry(index)+22)+'" class="topology-link '+line+'"/>'; }});
 servers.forEach((s,i)=>{const actual=liveServers.find(x=>x.url===s.url);svg+='<rect x="16" y="'+sy(i)+'" width="249" height="50" rx="8" class="topology-node"/><text x="29" y="'+(sy(i)+21)+'">'+escapeHTML(s.name.slice(0,28))+'</text><text x="29" y="'+(sy(i)+38)+'" class="topology-muted">'+escapeHTML(monitorHealth(actual))+' · '+escapeHTML(s.config_status)+'</text>';});
 pairs.forEach(([key,r],i)=>{svg+='<rect x="500" y="'+ry(i)+'" width="244" height="44" rx="8" class="topology-node"/><text x="513" y="'+(ry(i)+17)+'">'+escapeHTML(key.length>36?key.slice(0,33)+'…':key)+'</text><text x="513" y="'+(ry(i)+34)+'" class="topology-muted">'+escapeHTML(probeStatus(r))+' · '+fmt(probeStatus(r)==='healthy'?r.health?.latency_ms:null,' ms')+'</text>';});
 $('topology').innerHTML=servers.length?svg+'</svg><div class="topology-key"><span>━ Confirmed configuration</span><span>┄ Expected / observed</span>'+(rows.size>8?'<span>First 8 resolvers shown; all listed below</span>':'')+'</div>':'<div class="empty">Waiting for upstream discovery.</div>';
 $('resolverPanels').innerHTML=servers.map(s=>'<article class="panel monitor-resolvers"><div class="panel-heading"><div><h2>'+escapeHTML(s.name)+'</h2><p>Configuration: '+escapeHTML(s.config_status)+'</p>'+(s.direct_dns?'<p>Direct DNS '+escapeHTML(resolverName(s.direct_dns))+' · '+statusPill(probeStatus(s.direct_dns))+'</p>':'<p>Direct DNS: optional target in Connection settings</p>')+'</div><span class="badge">'+(s.rows||[]).length+' RESOLVERS</span></div>'+((s.rows||[]).length?'<div class="data-table-wrap"><table class="data-table resolver-table"><thead><tr><th>Resolver</th><th>Configured</th><th>Queries</th><th>DNS check</th><th>Probe latency</th><th>Pi-hole response</th></tr></thead><tbody>'+s.rows.map(r=>'<tr><td>'+escapeHTML(resolverName(r))+'<small>'+escapeHTML(r.name||'')+'</small></td><td>'+(r.configured===true?'Yes':r.configured===false?'Not configured':r.expected===true?'Expected':r.last_configured===true?'Last verified':'Unknown')+'</td><td>'+fmt(r.queries)+'</td><td>'+statusPill(probeStatus(r))+'<small>'+escapeHTML(r.health?.reason||'')+'</small></td><td>'+fmt(probeStatus(r)==='healthy'?r.health?.latency_ms:null,' ms')+'</td><td>'+fmt(r.response_ms,' ms')+'</td></tr>').join('')+'</tbody></table></div>':'<div class="empty">No upstreams reported. Verify Pi-hole API access or enter optional expected upstreams in settings.</div>')+'</article>').join('');
 $('systemCards').innerHTML=servers.map(s=>{
 const v=s.version?.version||{},sys=s.system?.system||{},ram=sys.memory?.ram||{},cpu=sys.cpu||{},total=ram.total,used=ram.used;
 const ver=k=>typeof v[k]?.local?.version==='string'?v[k].local.version:'—';
 return '<article class="panel health-system"><h2>'+escapeHTML(s.name)+' · system</h2><div class="system-fields"><div><small>Core</small><b>'+escapeHTML(ver('core'))+'</b></div><div><small>FTL</small><b>'+escapeHTML(ver('ftl'))+'</b></div><div><small>Web</small><b>'+escapeHTML(ver('web'))+'</b></div><div><small>CPU load (1m)</small><b>'+escapeHTML(cpu.load?.raw?.[0]??cpu.load?.[0]??'—')+'</b></div><div><small>Memory used</small><b>'+(Number.isFinite(total)&&total>0&&Number.isFinite(used)?pct(used/total):'—')+'</b></div><div><small>Host uptime</small><b>'+(Number.isFinite(sys.uptime)?(sys.uptime/86400).toFixed(1)+' days':'—')+'</b></div></div></article>';
 }).join('');
}
function renderEvents(m){
 const items=m.events||[];
 $('eventList').innerHTML=(m.archive_error?'<p class="data-error">'+escapeHTML(m.archive_error)+'</p>':'')+(items.length?'<div class="event-stack">'+items.map(e=>'<div class="event-row"><div>'+statusPill(e.status)+'<b>'+escapeHTML(e.label)+'</b></div><small>'+escapeHTML(fmtTime(e.ts))+'</small></div>').join('')+'</div>':'<div class="empty">No recorded events yet. Status transitions are recorded locally as checks run.</div>');
}
async function refreshMonitor(){
 if(monitorBusy)return;
 if(demo){renderMonitor();return;}
 monitorBusy=true;
 try{const r=await fetch('/api/monitor');if(!r.ok)throw Error('Health data unavailable');monitorState=await r.json();monitorError='';}
 catch{monitorError='Health check unavailable';}
 finally{monitorBusy=false;renderMonitor();}
}
function historyQuery(){
 const range=$('historyRange').value;
 if(range!=='custom')return 'days='+range;
 const from=Date.parse($('histFrom').value)/1000,until=Date.parse($('histUntil').value)/1000;
 if(!Number.isFinite(from)||!Number.isFinite(until)||from>=until)throw Error('Select a valid date range.');
 return new URLSearchParams({from:String(Math.floor(from)),until:String(Math.floor(until))}).toString();
}
async function loadArchive(){
 if(historyBusy)return;
 if(demo){const now=Date.now()/1000;archiveState={from:now-86400,until:now,series:data().servers.map((s,i)=>({url:s.url,samples:Array.from({length:48},(_,j)=>({ts:now-(47-j)*1800,total:23000+Math.round(2500*Math.sin(j/9+i)),blocked:4200+200*j/48,cached:5000,latency:10+i*5+Math.sin(j)*4,clients:12+i*4,availability:1,count:30}))})),resolver_series:[0,1].map(i=>({url:'192.0.2.'+(6+i)+'#'+(i?5335:53),samples:Array.from({length:48},(_,j)=>({ts:now-(47-j)*1800,latency:14+i*4+Math.sin(j)*4,availability:1,count:30}))}))};renderArchive();return;}
 historyBusy=true;$('loadHistory').disabled=true;
 try{const r=await fetch('/api/monitor/history?'+historyQuery());const payload=await r.json();if(!r.ok)throw Error(payload.error);archiveState=payload;renderArchive();}
 catch(e){$('archiveChart').textContent=e.message;archiveState=null;$('archiveLegend').innerHTML='';}
 finally{historyBusy=false;$('loadHistory').disabled=false;}
}
function renderArchive(){
 if(!archiveState)return;
 const metric=$('historyMetric').value,resolver=metric.startsWith('resolver_'),key=resolver?metric.slice(9):metric,scale=key==='availability'?100:1, series=(resolver?archiveState.resolver_series:archiveState.series)||[], colors=['#27b7a4','#e49a68','#8b91ef','#ed78aa','#8eb765','#d2aa4e'];
 const value=p=>key==='block_rate'||key==='cache_rate'?(Number.isFinite(p.total)&&p.total>0&&Number.isFinite(p[key==='block_rate'?'blocked':'cached'])?100*p[key==='block_rate'?'blocked':'cached']/p.total:null):p[key];
 const points=series.flatMap(s=>s.samples.filter(p=>Number.isFinite(value(p))).map(p=>value(p)*scale));
 if(!points.length){$('archiveChart').innerHTML='<div class="empty">No samples for this period. History is collected after the upgrade, so check again in a few minutes.</div>';$('archiveLegend').innerHTML='';return;}
 const W=800,H=250,L=55,R=15,T=15,B=36,plotW=W-L-R,plotH=H-T-B,max=key==='availability'||key==='block_rate'||key==='cache_rate'?Math.max(100,...points):Math.max(1,...points),x=t=>L+Math.max(0,Math.min(1,(t-archiveState.from)/Math.max(60,archiveState.until-archiveState.from)))*plotW,y=v=>T+plotH-v/max*plotH;
 let svg='<svg viewBox="0 0 '+W+' '+H+'" aria-label="Historical '+escapeHTML(key)+'" role="img">';
 for(let i=0;i<5;i++){const value=max*i/4;svg+='<line x1="'+L+'" x2="'+(W-R)+'" y1="'+y(value)+'" y2="'+y(value)+'"/><text x="'+(L-8)+'" y="'+(y(value)+4)+'" text-anchor="end">'+compact(value)+'</text>'; }
 for(let i=0;i<5;i++){const time=archiveState.from+(archiveState.until-archiveState.from)*i/4;svg+='<text x="'+x(time)+'" y="'+(H-9)+'" text-anchor="'+(i===0?'start':i===4?'end':'middle')+'">'+escapeHTML(new Date(time*1000).toLocaleDateString(undefined,{month:'short',day:'numeric'})+' '+new Date(time*1000).toLocaleTimeString(undefined,{hour:'2-digit',minute:'2-digit'}))+'</text>';}
 series.forEach((s,i)=>{let path='',prev=null;for(const p of s.samples){if(!Number.isFinite(value(p))){prev=null;continue;}const start=prev===null||p.ts-prev>(archiveState.step||1800)*1.6;path+=(start?'M':'L')+x(p.ts).toFixed(1)+','+y(value(p)*scale).toFixed(1)+' ';prev=p.ts;svg+='<circle cx="'+x(p.ts)+'" cy="'+y(value(p)*scale)+'" r="2" fill="'+colors[i%colors.length]+'"><title>'+escapeHTML(fmtTime(p.ts)+' · '+(value(p)*scale).toFixed(1))+'</title></circle>'; }svg+='<path d="'+path+'" stroke="'+colors[i%colors.length]+'" stroke-width="2" fill="none"/>';});
 $('archiveChart').innerHTML=svg+'</svg>';
 $('archiveLegend').innerHTML=series.map((s,i)=>{const count=s.samples.reduce((a,p)=>a+p.count,0),avail=count?s.samples.reduce((a,p)=>a+(p.availability||0)*p.count,0)/count:null;return '<div class="health-card"><span class="chart-series color-'+i+'"></span><b>'+escapeHTML(data().servers.find(v=>v.url===s.url)?.name||config.find(v=>v.url===s.url)?.name||s.url)+'</b><div class="health-value">'+pct(avail)+'</div><small>Observed availability · '+num(count)+' samples</small></div>';}).join('');
}
function downloadLocal(name,body,type){
 const url=URL.createObjectURL(new Blob([body],{type})),a=document.createElement('a');a.href=url;a.download=name;a.click();setTimeout(()=>URL.revokeObjectURL(url),1000);
}
async function compareNow(){
 $('runCompare').disabled=true;$('compareResults').textContent='Reading selected configurations…';$('exportCompare').classList.add('hidden');
 try{if(demo){comparisonState={names:['Raspberry Pi','TrueNAS'],checked_at:Date.now()/1000,comparisons:{lists:{main_count:8,secondary_count:7,only_main_count:1,only_secondary_count:0,different_count:0,only_main:[{key:'https://example.test/hosts'}],only_secondary:[],different:[]}}};}else{const r=await fetch('/api/monitor/compare?'+new URLSearchParams({source:$('compareSource').value,target:$('compareTarget').value}));comparisonState=await r.json();if(!r.ok)throw Error(comparisonState.error);}
 const c=comparisonState;
 $('compareResults').innerHTML='<p class="monitor-hint">Checked '+escapeHTML(fmtTime(c.checked_at))+' · '+escapeHTML(c.names.join(' vs '))+'</p>'+Object.entries(c.comparisons).map(([name,v])=>'<article class="compare-card"><div class="panel-heading"><h3>'+escapeHTML(name)+'</h3>'+statusPill(v.error?'unknown':v.only_main_count+v.only_secondary_count+v.different_count?'different':'healthy')+'</div>'+(v.error?'<p class="data-error">'+escapeHTML(v.error)+'</p>':'<div class="compare-grid"><div><small>'+escapeHTML(c.names[0])+'</small><b>'+num(v.main_count)+'</b></div><div><small>'+escapeHTML(c.names[1])+'</small><b>'+num(v.secondary_count)+'</b></div><div><small>Only main</small><b>'+num(v.only_main_count)+'</b></div><div><small>Only secondary</small><b>'+num(v.only_secondary_count)+'</b></div><div><small>Enabled differs</small><b>'+num(v.different_count)+'</b></div></div>'+[['Only '+c.names[0],v.only_main],['Only '+c.names[1],v.only_secondary],['Enabled state differs',v.different]].map(([label,rows])=>rows.length?'<details><summary>'+escapeHTML(label)+'</summary><ul>'+rows.map(r=>'<li>'+escapeHTML(r.key)+(r.main!==undefined?' · '+escapeHTML(r.main)+' → '+escapeHTML(r.secondary):'')+'</li>').join('')+'</ul></details>':'').join(''))+'</article>').join('');
 $('exportCompare').classList.remove('hidden');
 }catch(e){$('compareResults').textContent=e.message;comparisonState=null;}finally{$('runCompare').disabled=false;}
}
function enterMonitorPage(next){if(['overview','monitor','events'].includes(next)){renderMonitor();refreshMonitor();}if(next==='analytics')loadArchive();}
function initMonitor(){
 $('historyRange').addEventListener('change',()=>{const custom=$('historyRange').value==='custom';$('histFromLabel').classList.toggle('hidden',!custom);$('histUntilLabel').classList.toggle('hidden',!custom);if(!custom)loadArchive();else{$('histFrom').value=localDate(new Date(Date.now()-86400000));$('histUntil').value=localDate(new Date());}});
 $('historyMetric').addEventListener('change',renderArchive);
 $('loadHistory').addEventListener('click',loadArchive);
 $('runCompare').addEventListener('click',compareNow);
 $('exportCompare').addEventListener('click',()=>{if(comparisonState)downloadLocal('twinhole-comparison.json',JSON.stringify(comparisonState,null,2),'application/json');});
 $('exportHistory').addEventListener('click',()=>{if(!archiveState)return;const fields=['ts','availability','total','blocked','cached','latency','clients','count'];const body=['server,'+fields.join(','),...[...archiveState.series,...(archiveState.resolver_series||[])].flatMap(s=>s.samples.map(p=>[csvCell(s.url),...fields.map(k=>csvCell(p[k]))].join(',')))].join('\r\n');downloadLocal('twinhole-history.csv',body,'text/csv');});
 setInterval(()=>{if(live&&!document.hidden){refreshMonitor();if(page==='analytics'&&$('historyRange').value!=='custom')loadArchive();}},15000);
}

let smtpBusy=false;
function showDelivery(d){
 const parts=[];
 if(d?.last_test_success)parts.push('Last successful test: '+fmtTime(d.last_test_success));
 if(d?.last_auto_attempt)parts.push('Last automatic attempt: '+fmtTime(d.last_auto_attempt));
 if(d?.last_auto_success)parts.push('Last automatic delivery accepted: '+fmtTime(d.last_auto_success));
 if(d?.last_auto_error)parts.push('Automatic delivery error: '+d.last_auto_error);
 if(d?.last_error&&d.last_error!==d.last_auto_error)parts.push(d.last_error);
 $('smtpDelivery').textContent=parts.join(' · ')||'No delivery attempts since app startup.';
}
function showSMTPDiagnostics(c){
 const d=c.delivery||{},checks=c.checks||[];
 $('smtpDiagnostics').innerHTML='<div class="panel-heading"><h3>Automatic alert diagnostics</h3><span class="badge">'+(c.enabled?'ENABLED':'DISABLED')+'</span></div><p class="monitor-hint">'+(d.last_evaluation?'Last evaluation: '+escapeHTML(fmtTime(d.last_evaluation)):'Waiting for the first evaluation')+' · '+num(c.pending_count||0)+' queued event(s)'+(c.retry_at&&c.pending_count?' · retry after '+escapeHTML(fmtTime(c.retry_at)):'')+'</p>'+(d.worker_error?'<p class="data-error">'+escapeHTML(d.worker_error)+'</p>':'')+(checks.length?'<div class="data-table-wrap"><table class="data-table"><thead><tr><th>Check</th><th>Status</th><th>Consecutive checks</th><th>Notification</th></tr></thead><tbody>'+checks.map(x=>'<tr><td>'+escapeHTML(x.label)+'</td><td>'+statusPill(x.state)+'</td><td>'+num(x.count)+' / '+num(x.required)+'</td><td>'+escapeHTML(x.notification)+'</td></tr>').join('')+'</tbody></table></div>':'<p class="monitor-hint">'+(c.enabled?'No checks reported yet. Connect Pi-holes and enter expected upstream addresses if necessary.':'Enable automatic alerts and save settings to start checks.')+'</p>');
}
async function refreshSMTPDiagnostics(){
 if(demo||smtpBusy||page!=='settings')return;
 try{const r=await fetch('/api/notifications');if(r.ok){const c=await r.json();showDelivery(c.delivery);showSMTPDiagnostics(c);}}
 catch{}
}
function showSMTP(c){
 $('smtpEnabled').checked=!!c.enabled;$('smtpHost').value=c.host||'';$('smtpPort').value=String(c.port||587);
 $('smtpSecurity').value=c.security||'starttls';$('smtpUsername').value=c.username||'';$('smtpSender').value=c.sender||'';
 $('smtpRecipients').value=(c.recipients||[]).join(', ');$('smtpFailures').value=String(c.failure_checks||2);$('smtpRecoveryChecks').value=String(c.recovery_checks||2);
 for(const [id,key] of [['smtpApi','api_alerts'],['smtpDns','dns_alerts'],['smtpBlocking','blocking_alerts'],['smtpRecovery','recoveries']])$(id).checked=c[key]!==false;
 $('smtpPassword').value='';$('smtpPassword').placeholder=c.has_password?'Saved · leave blank to keep':'Enter password';
 $('smtpClear').checked=false;$('smtpState').textContent=c.enabled?'ALERTS ENABLED':c.host?'SMTP SAVED · ALERTS OFF':'NOT CONFIGURED';
 $('smtpTest').disabled=!c.host;showDelivery(c.delivery);showSMTPDiagnostics(c);
}
async function loadSMTP(){
 if(smtpBusy)return;
 if(demo){$('smtpStatus').textContent='Demo only. SMTP is disabled in this preview.';return;}
 smtpBusy=true;
 try{const r=await fetch('/api/notifications');const c=await r.json();if(!r.ok)throw Error(c.error||'SMTP settings unavailable');showSMTP(c);$('smtpStatus').textContent='';}
 catch(e){$('smtpStatus').textContent=e.message;}
 finally{smtpBusy=false;}
}
function smtpPayload(){
 return {enabled:$('smtpEnabled').checked,host:$('smtpHost').value.trim(),port:Number($('smtpPort').value),security:$('smtpSecurity').value,username:$('smtpUsername').value.trim(),password:$('smtpPassword').value||null,clear_password:$('smtpClear').checked,sender:$('smtpSender').value.trim(),recipients:$('smtpRecipients').value.split(',').map(s=>s.trim()).filter(Boolean),failure_checks:Number($('smtpFailures').value),recovery_checks:Number($('smtpRecoveryChecks').value),api_alerts:$('smtpApi').checked,dns_alerts:$('smtpDns').checked,blocking_alerts:$('smtpBlocking').checked,recoveries:$('smtpRecovery').checked};
}
async function smtpAction(test){
 if(smtpBusy)return;
 if(demo){$('smtpStatus').textContent='Demo only. No emails will be sent.';return;}
 smtpBusy=true;$('smtpSave').disabled=true;$('smtpTest').disabled=true;$('smtpReload').disabled=true;
 $('smtpStatus').textContent=test?'Sending test email using saved settings…':'Saving SMTP settings…';
 try{
  const r=await fetch('/api/notifications'+(test?'/test':''),{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(test?{}:smtpPayload())});
  const c=await r.json();if(c.delivery)showDelivery(c.delivery);if(!r.ok)throw Error(c.error||'SMTP operation failed.');
  if(!test){showSMTP(c);}
  $('smtpStatus').textContent=test?'Test message accepted by the SMTP server. Check your inbox or spam folder.':'SMTP settings saved.';
 }catch(e){$('smtpStatus').textContent=e.message;}
 finally{smtpBusy=false;$('smtpSave').disabled=false;$('smtpTest').disabled=!$('smtpHost').value.trim();$('smtpReload').disabled=false;}
}
function initSMTP(){
 $('smtpForm').addEventListener('submit',e=>{e.preventDefault();smtpAction(false);});
 $('smtpTest').addEventListener('click',()=>smtpAction(true));
 $('smtpReload').addEventListener('click',loadSMTP);
 $('smtpSecurity').addEventListener('change',e=>{$('smtpPort').value=e.target.value==='tls'?'465':'587';});
 $('smtpTest').disabled=true;
 setInterval(()=>{if(!document.hidden)refreshSMTPDiagnostics();},5000);
}
