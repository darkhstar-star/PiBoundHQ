'use strict';
const $ = id => document.getElementById(id);
const escapeHTML = value => String(value ?? '').replace(/[&<>"']/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
const num = n => new Intl.NumberFormat().format(Math.round(Number(n) || 0));
const formatHoursMinutes = seconds => Number.isFinite(seconds)&&seconds>=0?Math.floor(seconds/3600)+':'+String(Math.floor(seconds%3600/60)).padStart(2,'0')+' h:mm':'—';
const readableMetric = (n,key='')=>{if(typeof n!=='number'||!Number.isFinite(n))return String(n??'—');if(/(?:^|[._])(?:uptime|time[._]up)(?:$|[._])/i.test(key))return formatHoursMinutes(n);if(Number.isInteger(n))return new Intl.NumberFormat().format(n);if(n!==0&&Math.abs(n)<.05)return n<0?'−< 0.1':'< 0.1';return new Intl.NumberFormat(undefined,{minimumFractionDigits:1,maximumFractionDigits:1}).format(n);};
const compact = n => new Intl.NumberFormat(undefined,{notation:'compact',maximumFractionDigits:1}).format(Number(n)||0);
let state={configured:false,servers:[],updated:null}, config=[], filter='all', page='overview', demo=false, busy=false, live=true, connectionError='', themePreference='system', browserRefresh=2000, overviewLayout='all', lastBrowserRefresh=0;
const titles={maintenance:'Pi-hole maintenance',infrastructure:'DNS infrastructure',monitor:'DNS health & redundancy',analytics:'Historical analytics',compare:'Configuration comparison',events:'Health events',overview:'Network overview',servers:'Your Pi-hole servers',domains:'Where your DNS goes',queries:'Every DNS request, in detail',clients:'The devices behind your DNS',dns:'Inside your DNS resolvers',network:'Your network, mapped',rules:'The rules protecting your home',history:'A longer view of your network',system:'Under the hood',logs:'What your Pi-holes are saying',explorer:'All your available Pi-hole data',settings:'Make yourself connected'};
function readPreference(key,fallback){try{return localStorage.getItem('twinhole.'+key)??fallback;}catch{return fallback;}}
function writePreference(key,value){try{localStorage.setItem('twinhole.'+key,value);}catch{}}
function setTheme(value){
 themePreference=['system','light','dark'].includes(value)?value:'system';
 if(themePreference==='system')document.documentElement.removeAttribute('data-theme');
 else document.documentElement.setAttribute('data-theme',themePreference);
 $('theme').value=themePreference;writePreference('theme',themePreference);
}
const SKINS={default:'#188d80',blue:'#2563eb',purple:'#8b5cf6',pink:'#db2777',red:'#dc2626',amber:'#d97706',green:'#16a34a',slate:'#64748b'};
function skinHsl(hex){
 const rgb=[1,3,5].map(i=>parseInt(hex.slice(i,i+2),16)/255),max=Math.max(...rgb),min=Math.min(...rgb),d=max-min,l=(max+min)/2;
 let h=0,s=0;if(d){s=d/(1-Math.abs(2*l-1));h=max===rgb[0]?((rgb[1]-rgb[2])/d+6)%6:max===rgb[1]?(rgb[2]-rgb[0])/d+2:(rgb[0]-rgb[1])/d+4;h*=60;}
 return {h:Math.round(h),s:Math.round(s*100)};
}
function setSkin(mode,hex){
 if(mode!=='custom'&&!Object.prototype.hasOwnProperty.call(SKINS,mode))mode='default';
 if(typeof hex!=='string'||!/^#[0-9a-f]{6}$/i.test(hex))hex=SKINS.default;
 const selected=mode==='custom'?hex.toLowerCase():SKINS[mode],{h,s}=skinHsl(selected),root=document.documentElement;
 if(mode==='default')root.removeAttribute('data-skin');else root.setAttribute('data-skin',mode);
 root.style?.setProperty('--skin-base',selected);root.style?.setProperty('--skin-hue',String(h));root.style?.setProperty('--skin-sat',Math.max(0,Math.min(s,90))+'%');
 $('skinPreset').value=mode;$('skinColor').value=selected;writePreference('skinPreset',mode);
 if(mode==='custom')writePreference('skinColor',selected);
}
function initPreferences(){
 setTheme(readPreference('theme','system'));
 setSkin(readPreference('skinPreset','default'),readPreference('skinColor',SKINS.default));
 live=readPreference('live','true')!=='false';$('liveUpdates').checked=live;
 browserRefresh=Number(readPreference('refreshRate','2000'));if(![2000,5000,10000].includes(browserRefresh))browserRefresh=2000;
 $('refreshRate').value=String(browserRefresh);overviewLayout=readPreference('overviewLayout','all');if(!['all','health','compact','custom'].includes(overviewLayout))overviewLayout='all';$('overviewLayout').value=overviewLayout;
 document.documentElement.classList?.toggle('sidebar-collapsed',readPreference('sidebarCollapsed','false')==='true');

}
function demoState(){
 const now=Math.floor(Date.now()/600)*600;
 return {configured:true,updated:Date.now()/1000,servers:[0,1].map(i=>{
 const history=Array.from({length:144},(_,j)=>{const total=Math.round(160+85*Math.sin(j/8+i)+45*Math.sin(j/3)+((j*17)%95));return {timestamp:now-(143-j)*600,total,blocked:Math.round(total*(.18+i*.035))};});
 const increment=Math.floor(Date.now()/3000)%200;history[143].total+=increment;history[143].blocked+=Math.floor(increment*.2);
 const total=history.reduce((n,x)=>n+x.total,0),blocked=history.reduce((n,x)=>n+x.blocked,0);
 return {name:i?'TrueNAS':'Raspberry Pi',url:i?'http://truenas.example:8080':'http://raspberrypi.example',online:true,data_at:Date.now()/1000,latency_ms:i?8:12,warnings:[],summary:{queries:{total,blocked,percent_blocked:blocked/total*100,cached:Math.round(total*.36),frequency:2.4},clients:{active:i?12:18,total:i?15:22},gravity:{domains_being_blocked:324192}},blocking:{blocking:'enabled'},history:{history},top_blocked:{domains:['analytics.example','ads.example','telemetry.example','tracking.example','metrics.example'].map((domain,j)=>({domain,count:Math.round(1700/(j+1)+i*97)}))},top_allowed:{domains:['video.example','cloud.example','photos.example','mail.example','cdn.example'].map((domain,j)=>({domain,count:Math.round(3600/(j+1)+i*132)}))}};
 })};
}
function data(){return demo?demoState():state;}
function serverChoices(){return demo?demoState().servers:(state.connections?.length?state.connections:config.length?config:state.servers||[]);}
function serverOptions(){return serverChoices().map((c,i)=>'<option value='+i+'>'+escapeHTML(c.name||'Pi-hole '+(i+1))+'</option>').join('');}
function selectPair(a,b){const options=serverOptions(),count=serverChoices().length,first=$(a),second=$(b),oldA=first.value,oldB=second.value;first.innerHTML=options;second.innerHTML=options;first.value=oldA!==''&&Number(oldA)<count?oldA:'0';second.value=oldB!==''&&Number(oldB)<count&&oldB!==first.value?oldB:(first.value==='0'?'1':'0');}
function selected(s){return filter==='all'?s.servers:s.servers.filter((_,i)=>String(i)===filter);}
function totals(servers){return servers.filter(s=>s.online).reduce((a,s)=>{const q=s.summary?.queries||{};for(const key of ['total','blocked','cached'])a[key]+=Number(q[key])||0;return a;},{total:0,blocked:0,cached:0});}
function metric(label,value,note,icon){return `<button type="button" class="metric" data-drill="${label==='Queries blocked'||label==='Blocked percentage'?'blocked':label==='Answered from cache'?'cache':'queries'}"><div class="metric-label">${label}</div><span class="metric-icon">${icon}</span><div class="metric-value">${value}</div><div class="metric-note">${note}</div></button>`;}
function render(){
 const s=data();const choices=serverChoices();if(filter!=='all'&&Number(filter)>=choices.length)filter='all';const servers=selected(s), t=totals(servers), online=servers.filter(s=>s.online).length, pct=t.total?t.blocked/t.total*100:0;
 $('modeBadge').textContent=demo?'DEMO DATA':'LOCAL';
 $('notice').textContent=connectionError&&!demo?connectionError:demo?'Demo preview · All numbers and domains below are sample data. Turn off Demo data to connect your Pi-holes.':!s.configured?'Your dashboard is ready. Open Connection settings to add one to four Pi-holes.':!s.updated?'Connecting to your Pi-holes. The first check can take a moment.':online<servers.length?'Some selected servers are unreachable. Live totals include only responding servers. Cached server statistics are marked stale.':'';
 $('metrics').innerHTML=metric('Total DNS queries',online?num(t.total):'—','Requests in the last 24 hours','↗')+metric('Queries blocked',online?num(t.blocked):'—','Unwanted requests filtered','⊘')+metric('Blocked percentage',online?pct.toFixed(1)+'%':'—','Weighted across selected servers','◉')+metric('Answered from cache',online?num(t.cached):'—',online?`<em>${(t.total?t.cached/t.total*100:0).toFixed(1)}%</em> of all queries`:'Waiting for live data','▧');
 const recent=s.updated&&Date.now()/1000-s.updated<20;
 $('updated').textContent=demo?'Sample data':connectionError?'Connection lost · last data retained':s.updated?(!live?'Paused · ':recent&&online===servers.length&&online?'Live · ':'Last check · ')+new Date(s.updated*1000).toLocaleTimeString([],{hour:'2-digit',minute:'2-digit',second:'2-digit'}):'Waiting for first update';
 $('liveDot').className=live&&(demo||recent&&online===servers.length&&online&&!connectionError)?'teal live-pulse':!live?'paused-dot':'orange';
 drawChart(servers.filter(s=>s.online));drawDonut(t,online);renderServers(servers);renderDomains('blockedDomains',servers,'top_blocked');renderDomains('allowedDomains',servers,'top_allowed');
 $('serverFilters').innerHTML='<button data-filter="all" class="'+(filter==='all'?'selected':'')+'">All Pi-holes</button>'+choices.map((c,i)=>'<button data-filter="'+i+'" class="'+(filter===String(i)?'selected':'')+'">'+escapeHTML(c.name)+'</button>').join('');
 $('serverFilters').querySelectorAll('[data-filter]').forEach(b=>b.onclick=()=>{filter=b.dataset.filter;render();});
 document.querySelectorAll('[data-page="compare"]').forEach(b=>b.classList.toggle('hidden',choices.length<2));
 applyPage();
 if(typeof renderMonitor==='function')renderMonitor();
}
function drawChart(servers){
 const buckets=new Map();
 servers.forEach(s=>(s.history?.history||[]).forEach(x=>{const k=Math.round(x.timestamp/600)*600,prev=buckets.get(k)||{total:0,blocked:0};prev.total+=Number(x.total)||0;prev.blocked+=Number(x.blocked)||0;buckets.set(k,prev);}));
 const values=[...buckets].sort((a,b)=>a[0]-b[0]);
 if(!values.length){$('chart').innerHTML='<div class="empty">Traffic history will appear after a successful connection.</div>';return;}
 const width=700,height=210,left=40,right=10,top=12,bottom=30,plotH=height-top-bottom,plotW=width-left-right;
 const max=Math.max(1,...values.map(([,x])=>x.total)),start=values[0][0],end=values[values.length-1][0];
 const x=t=>left+(t-start)/Math.max(600,end-start)*plotW,y=v=>top+plotH-v/max*plotH;
 let svg=`<svg viewBox="0 0 ${width} ${height}" role="img" aria-label="Allowed and blocked DNS query counts over the last 24 hours"><defs><linearGradient id="fill" x1="0" x2="0" y1="0" y2="1"><stop offset="0%" stop-color="var(--teal)" stop-opacity=".18"/><stop offset="100%" stop-color="var(--teal)" stop-opacity=".01"/></linearGradient></defs>`;
 for(let i=0;i<4;i++){const v=max*i/3;svg+=`<line x1="${left}" x2="${width-right}" y1="${y(v)}" y2="${y(v)}"/><text x="${left-9}" y="${y(v)+3}" text-anchor="end">${compact(v)}</text>`;}
 for(let i=0;i<5;i++){const time=start+(end-start)*i/4;svg+=`<text x="${x(time)}" y="${height-6}" text-anchor="${i===0?'start':i===4?'end':'middle'}">${new Date(time*1000).toLocaleTimeString([],{hour:'2-digit',minute:'2-digit'})}</text>`;}
 const line=key=>values.map(([t,v],i)=>(i?'L':'M')+x(t).toFixed(1)+','+y(key==='allowed'?v.total-v.blocked:v.blocked).toFixed(1)).join(' ');
 const allowed=line('allowed'),blocked=line('blocked');
 svg+=`<path d="${allowed} L${x(end)},${y(0)} L${x(start)},${y(0)} Z" fill="url(#fill)"/><path d="${allowed}" fill="none" stroke="var(--teal)" stroke-width="2" stroke-linejoin="round"/><path d="${blocked}" fill="none" stroke="var(--orange)" stroke-width="1.8" stroke-linejoin="round"/>`;
 values.forEach(([t,v])=>{svg+=`<circle cx="${x(t)}" cy="${y(v.total-v.blocked)}" r="5" fill="transparent"><title>${escapeHTML(new Date(t*1000).toLocaleString())}: ${num(v.total-v.blocked)} allowed, ${num(v.blocked)} blocked</title></circle>`;});
 $('chart').innerHTML=svg+'</svg>';
}
function drawDonut(t,online){
 const pct=t.total?t.blocked/t.total*100:0,c=2*Math.PI*65;
 $('donut').innerHTML=`<div class="donut-wrap"><svg viewBox="0 0 168 168" aria-label="${pct.toFixed(1)} percent blocked"><circle cx="84" cy="84" r="65" fill="none" stroke="var(--chart-track)" stroke-width="15"/><circle cx="84" cy="84" r="65" fill="none" stroke="var(--teal)" stroke-width="15" stroke-dasharray="${c*(100-pct)/100} ${c}"/><circle cx="84" cy="84" r="65" fill="none" stroke="var(--orange)" stroke-width="15" stroke-dasharray="${c*pct/100} ${c}" stroke-dashoffset="-${c*(100-pct)/100}"/></svg><div class="donut-center"><strong>${online?pct.toFixed(1)+'%':'—'}</strong><span>queries blocked</span></div></div>`;
 $('blockLegend').innerHTML=`<div class="block-legend"><span><i class="teal"></i>Allowed</span><b>${online?num(t.total-t.blocked):'—'}</b></div><div class="block-legend"><span><i class="orange"></i>Blocked</span><b>${online?num(t.blocked):'—'}</b></div>`;
}
function renderServers(servers){
 $('serverCards').innerHTML=servers.length?servers.map(s=>{
 const q=s.summary?.queries||{},known=!!s.summary,status=!s.online?(s.stale?'Offline · stale':'Unreachable'):s.blocking?.blocking==='enabled'?'Blocking enabled':s.blocking?.blocking==='disabled'?'Blocking disabled':'API connected';
 return `<article class="server-card"><div class="server-head"><div class="server-symbol">▤</div><div><h3><button class="text-button" data-server-detail="${escapeHTML(s.url)}">${escapeHTML(s.name)} ↗</button></h3><p>${escapeHTML(s.url)}</p></div><span class="server-status ${!s.online||s.blocking?.blocking==='disabled'?'bad':''}">${status}</span></div>${s.error?`<p class="server-error">${escapeHTML(s.error)}</p>`:''}<div class="server-numbers"><div><span>DNS queries</span><strong>${known?num(q.total):'—'}</strong></div><div><span>Blocked</span><strong>${known?num(q.blocked):'—'}</strong></div><div><span>Active clients</span><strong>${s.summary?.clients?num(s.summary.clients.active):'—'}</strong></div><div><span>Blocklist domains</span><strong>${s.summary?.gravity?compact(s.summary.gravity.domains_being_blocked):'—'}</strong></div></div><div class="server-tail"><span>${s.stale?'Last data: '+new Date(s.data_at*1000).toLocaleString():s.online?'API round trip '+num(s.latency_ms)+' ms':'Waiting for connection'}</span>${demo?'':`<a href="${escapeHTML(s.url)}/admin/" target="_blank" rel="noopener noreferrer">Open Pi-hole ↗</a>`}</div>${s.warnings?.length?'<p class="server-error">Some statistics unavailable: '+escapeHTML(s.warnings.join(' · '))+'</p>':''}</article>`;
 }).join(''):'<div class="panel empty">Your Pi-holes will appear here once connected.</div>';
}
function renderDomains(id,servers,key){
 const counts=new Map();servers.filter(s=>s.online).forEach(s=>(s[key]?.domains||[]).forEach(x=>counts.set(x.domain,(counts.get(x.domain)||0)+(Number(x.count)||0))));
 const items=[...counts].sort((a,b)=>b[1]-a[1]).slice(0,5),max=items[0]?.[1]||1;
 $(id).innerHTML=items.length?items.map(([name,count],i)=>`<button type="button" class="domain-row" data-domain="${escapeHTML(name)}"><span class="domain-index">0${i+1}</span><span class="domain-name" title="${escapeHTML(name)}">${escapeHTML(name)}</span><span class="bar"><span data-width="${count/max*100}"></span></span><span class="domain-count">${num(count)}</span></button>`).join(''):'<div class="empty">No domain statistics available yet.</div>';
 $(id).querySelectorAll('[data-width]').forEach(e=>e.style.width=e.dataset.width+'%');
}
function applyPage(){
 const advanced=isAdvanced(), professional=['infrastructure','monitor','analytics','compare','events','maintenance'].includes(page);
 for(const name of ['infrastructure','monitor','analytics','compare','events','maintenance'])$(name+'Page').classList.toggle('hidden',page!==name);
 $('infraOverview').classList.toggle('hidden',page!=='overview'||!state.infrastructure?.updated||demo);$('infraOverviewNote').textContent=state.infrastructure?'Redundancy: '+state.infrastructure.status+' · Last checked '+(state.infrastructure.updated?new Date(state.infrastructure.updated*1000).toLocaleTimeString():'—'):'';
 $('quickHealth').classList.toggle('hidden',page!=='overview'||overviewLayout==='compact');
 $('explorer').classList.toggle('hidden',!advanced);
 $('crumb').textContent=document.querySelector('.nav[data-page="'+page+'"]')?.textContent.trim()||'Overview';
 $('pageTitle').innerHTML=escapeHTML(titles[page])+'<span>.</span>';
 $('settings').classList.toggle('hidden',page!=='settings');$('dashboard').classList.toggle('hidden',page==='settings'||advanced||professional);
 document.querySelector('.metrics').classList.toggle('hidden',!['overview','servers'].includes(page));
 document.querySelector('.middle-grid').classList.toggle('hidden',page!=='overview'||overviewLayout!=='all');
 document.querySelector('.server-grid').classList.toggle('hidden',!['overview','servers'].includes(page)||page==='overview'&&overviewLayout==='compact');
 document.querySelector('.section-heading').classList.toggle('hidden',!['overview','servers'].includes(page)||page==='overview'&&overviewLayout==='compact');
 document.querySelector('.bottom-grid').classList.toggle('hidden',!['overview','domains'].includes(page)||page==='overview'&&overviewLayout!=='all');
 document.querySelector('.toolbar').classList.toggle('hidden',page==='settings'||professional);
 document.querySelectorAll('.nav').forEach(b=>b.classList.toggle('active',b.dataset.page===page));
 if(typeof renderSyncPermission==='function')renderSyncPermission();
 if(page==='overview'&&overviewLayout==='custom'&&typeof applyCustomWidgets==='function')applyCustomWidgets();
}
function resizeConfig(){const n=Number($('serverCount').value);$('configFields').querySelectorAll('fieldset').forEach((el,i)=>{el.disabled=i>=n;el.classList.toggle('hidden',i>=n);});}
function renderApiPermissions(){const el=$('apiPermissionInfo');if(!el)return;const yn=v=>v===true?'Enabled':v===false?'Disabled':'Checking…';el.innerHTML='<strong>API permissions</strong> · Synchronization: '+yn(state.writes_enabled)+' · Maintenance: '+yn(state.maintenance_enabled)+' · Log deletion: '+yn(state.log_flush_enabled)+'<p>Enter the Pi-hole application password below. Enable permitted actions in Pi-hole (Web interface / API → Advanced settings) and PiBoundHQ deployment flags TWINHOLE_ENABLE_WRITES or TWINHOLE_ENABLE_MAINTENANCE. A separate API key is not needed.</p>'; }
function renderSettings(){renderApiPermissions();
 $('serverCount').value=String(Math.max(1,config.length));$('configFields').innerHTML=[0,1,2,3].map(i=>{const c=config[i]||{};return `<fieldset><legend>Pi-hole ${i+1}</legend><label>Display name<input type="text" name="name${i}" maxlength="60" value="${escapeHTML(c.name||'Pi-hole '+(i+1))}" required></label><label>Pi-hole address<input type="url" name="url${i}" value="${escapeHTML(c.url||'')}" placeholder="http://10.77.42.10:8080" required></label><label>Pi-hole DNS address (optional)<input type="text" name="dnsTarget${i}" value="${escapeHTML(c.dns_target||'')}" placeholder="10.77.42.10#53"><small>Private LAN IP and optional #port. Enter the actual Pi-hole listener, not its Unbound upstream.</small></label><label>Expected upstreams (optional)<input type="text" name="expected${i}" value="${escapeHTML((c.expected_upstreams||[]).join(', '))}" placeholder="10.77.42.6#53, 10.77.42.14#5335"><small>Explicit upstream addresses for alert monitoring, even if not reported by the Pi-hole API.</small></label><label>Pi-hole API app password <span class="credential-state">${c.has_password?'· Saved':'· Not set'}</span><input type="password" name="password${i}" autocomplete="new-password" placeholder="${c.has_password?'Saved · leave blank to keep':'Paste Pi-hole v6 app password'}"><small>The same application password authenticates API monitoring and permitted write actions. Leave blank to keep an existing password; a changed URL needs its own credential.</small></label><label class="check"><input type="checkbox" name="insecure${i}" ${c.insecure_tls?'checked':''}> Allow self-signed HTTPS certificate</label><small>Enable only for a trusted Pi-hole on your home network.</small></fieldset>`;}).join('');resizeConfig();
}
async function refresh(){
 if(busy)return;lastBrowserRefresh=Date.now();if(demo){render();return;}busy=true;$('refresh').disabled=true;
 try{const response=await fetch('/api/stats');if(response.status===401){if(!document.getElementById('otpRecovery')||document.getElementById('otpRecovery').classList.contains('hidden'))location.replace('/login');return;}if(!response.ok)throw Error('Dashboard request failed. Reload to sign in again.');const next=await response.json();const changed=next.updated!==state.updated||next.configured!==state.configured||connectionError;state=next;connectionError='';renderApiPermissions();if(typeof renderSyncPermission==='function')renderSyncPermission();if(state.role==='viewer'){document.documentElement.classList.add('viewer-mode');}if(changed||!state.updated||Date.now()/1000-state.updated>=20)render();}
 catch(error){connectionError='Dashboard connection lost. Retrying automatically while live updates are enabled. Last data is retained.';render();}
 finally{busy=false;$('refresh').disabled=false;}
}
document.querySelectorAll('[data-page]').forEach(b=>b.addEventListener('click',()=>navigate(b.dataset.page)));
$('serverCount').addEventListener('change',resizeConfig);
$('theme').addEventListener('change',e=>setTheme(e.target.value));
$('skinPreset').addEventListener('change',e=>setSkin(e.target.value,readPreference('skinColor',SKINS.default)));
$('skinColor').addEventListener('input',e=>setSkin('custom',e.target.value));
$('skinHexButton').addEventListener('click',()=>{const value=prompt('Enter a hex colour such as #8b5cf6',$('skinColor').value);if(value===null)return;if(!/^#[0-9a-f]{6}$/i.test(value.trim())){alert('Use a six-digit hex colour, for example #8b5cf6.');return;}setSkin('custom',value.trim());});
$('liveUpdates').addEventListener('change',e=>{live=e.target.checked;writePreference('live',String(live));render();if(live){refresh();refreshMonitor();}});
$('demo').addEventListener('change',e=>{demo=e.target.checked;archiveState=null;comparisonState=null;$('compareResults').textContent='Run a comparison to see differences.';$('exportCompare').classList.add('hidden');render();if(!demo){refresh();refreshMonitor();}if(isAdvanced())loadDetail();if(page==='analytics')loadArchive();});
$('refresh').addEventListener('click',()=>{refresh();refreshMonitor();if(isAdvanced())loadDetail();if(page==='analytics')loadArchive();});
$('navSearch').addEventListener('input',e=>{const query=e.target.value.toLowerCase();document.querySelectorAll('.nav').forEach(b=>b.classList.toggle('hidden',!b.textContent.toLowerCase().includes(query)));});
$('refreshRate').addEventListener('change',e=>{browserRefresh=Number(e.target.value);writePreference('refreshRate',String(browserRefresh));});
$('overviewLayout').addEventListener('change',e=>{overviewLayout=e.target.value;writePreference('overviewLayout',overviewLayout);if(typeof restoreWidgetOrder==='function'&&overviewLayout!=='custom')restoreWidgetOrder();applyPage();});
$('sidebarToggle').addEventListener('click',()=>{const collapsed=document.documentElement.classList.toggle('sidebar-collapsed');writePreference('sidebarCollapsed',String(collapsed));});
$('fullscreen').addEventListener('click',()=>{if(document.fullscreenElement)document.exitFullscreen?.();else document.documentElement.requestFullscreen?.().catch(()=>{});});
$('adminPasswordForm').addEventListener('submit',async e=>{
 e.preventDefault();if(demo){$('adminStatus').textContent='Demo mode: no password changes.';return;}const password=$('adminNew').value,confirmation=$('adminConfirm').value;if(password!==confirmation){$('adminStatus').textContent='Passwords do not match.';return;}const current=$('adminCurrent').value;$('adminChange').disabled=true;$('adminStatus').textContent='Saving password…';try{const r=await fetch('/api/admin/password',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({current,password,confirmation})});const d=await r.json();if(!r.ok)throw Error(d.error||'Password change failed.');e.target.reset();$('adminStatus').textContent='Password changed. Reload and sign in as admin with the new password. You may now remove the legacy DASHBOARD_PASSWORD environment variable on the next deployment.';$('adminChange').disabled=false;live=false;$('liveUpdates').checked=false;}catch(error){$('adminStatus').textContent=error.message;$('adminChange').disabled=false;}
});
$('configForm').addEventListener('submit',async e=>{
 e.preventDefault();const form=new FormData(e.target),button=e.target.querySelector('button[type=submit]');button.disabled=true;$('saveStatus').textContent='Saving connections…';
 try{const count=Number($('serverCount').value);if(count<config.length&&!confirm('Remove the extra connections from PiBoundHQ? Pi-hole itself will not be modified; monitoring agents for removed sources become stats-only.'))return;const servers=Array.from({length:count},(_,i)=>({name:form.get('name'+i),url:form.get('url'+i),password:form.get('password'+i)||null,insecure_tls:form.has('insecure'+i),expected_upstreams:String(form.get('expected'+i)||'').split(',').map(x=>x.trim()).filter(Boolean),dns_target:String(form.get('dnsTarget'+i)||'').trim()}));const r=await fetch('/api/config',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({servers})});const result=await r.json();if(!r.ok)throw Error(result.error||'Could not save settings.');const c=await fetch('/api/config');config=(await c.json()).servers;renderSettings();demo=false;$('demo').checked=false;page='overview';monitorState={servers:[],events:[],updated:null};state={configured:true,servers:[],updated:null,connections:config};render();await refresh();$('saveStatus').textContent='Saved. Connection checks are running.';}
 catch(error){$('saveStatus').textContent=error.message;}finally{button.disabled=false;}
});
(async()=>{initPreferences();initExplorer();initMonitor();initSMTP();if(typeof initInfrastructure==='function')initInfrastructure();if(typeof initMaintenance==='function')initMaintenance();renderSettings();render();try{const r=await fetch('/api/config');if(r.ok){config=(await r.json()).servers;renderSettings();}}catch{}await refresh();refreshMonitor();await loadCatalog();const route=location.hash.slice(1);if(titles[route])navigate(route);setInterval(()=>{if(live&&!document.hidden&&Date.now()-lastBrowserRefresh>=browserRefresh)refresh();},1000);document.addEventListener('visibilitychange',()=>{if(live&&!document.hidden)refresh();});})();
