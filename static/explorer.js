'use strict';
const DEFAULT_CATALOG=[{"id": "queries", "title": "Query log", "rows_key": "queries", "group": "activity"}, {"id": "suggestions", "title": "Query filter suggestions", "rows_key": null, "group": "activity"}, {"id": "top_clients", "title": "Top clients", "rows_key": "clients", "group": "clients"}, {"id": "blocked_clients", "title": "Top blocked clients", "rows_key": "clients", "group": "clients"}, {"id": "recent_blocked", "title": "Recently blocked domains", "rows_key": "blocked", "group": "activity"}, {"id": "query_types", "title": "DNS query types", "rows_key": null, "group": "dns"}, {"id": "upstreams", "title": "Upstream resolvers", "rows_key": "upstreams", "group": "dns"}, {"id": "summary", "title": "Full summary", "rows_key": null, "group": "activity"}, {"id": "top_allowed", "title": "Top allowed domains", "rows_key": "domains", "group": "domains"}, {"id": "top_blocked", "title": "Top blocked domains", "rows_key": "domains", "group": "domains"}, {"id": "history", "title": "Traffic history", "rows_key": "history", "group": "history"}, {"id": "client_history", "title": "Client activity history", "rows_key": null, "group": "history"}, {"id": "db_summary", "title": "Historical summary", "rows_key": null, "group": "history"}, {"id": "db_history", "title": "Historical traffic", "rows_key": "history", "group": "history"}, {"id": "db_clients_history", "title": "Historical client activity", "rows_key": null, "group": "history"}, {"id": "db_top_clients", "title": "Historical top clients", "rows_key": "clients", "group": "history"}, {"id": "db_top_domains", "title": "Historical top domains", "rows_key": "domains", "group": "history"}, {"id": "db_upstreams", "title": "Historical upstreams", "rows_key": "upstreams", "group": "history"}, {"id": "db_query_types", "title": "Historical query types", "rows_key": null, "group": "history"}, {"id": "devices", "title": "Network devices", "rows_key": "devices", "group": "network"}, {"id": "gateway", "title": "Gateway", "rows_key": null, "group": "network"}, {"id": "interfaces", "title": "Network interfaces", "rows_key": null, "group": "network"}, {"id": "routes", "title": "Network routes", "rows_key": null, "group": "network"}, {"id": "leases", "title": "DHCP leases", "rows_key": "leases", "group": "network"}, {"id": "lists", "title": "Subscribed lists", "rows_key": "lists", "group": "rules"}, {"id": "domains", "title": "Allow and deny rules", "rows_key": "domains", "group": "rules"}, {"id": "groups", "title": "Groups", "rows_key": "groups", "group": "rules"}, {"id": "clients", "title": "Configured clients", "rows_key": "clients", "group": "rules"}, {"id": "local_dns", "title": "Local DNS records", "rows_key": null, "group": "rules"}, {"id": "local_cname", "title": "Local CNAME records", "rows_key": null, "group": "rules"}, {"id": "blocking", "title": "Blocking state and timer", "rows_key": null, "group": "dns"}, {"id": "system", "title": "System resources", "rows_key": null, "group": "system"}, {"id": "host", "title": "Host information", "rows_key": null, "group": "system"}, {"id": "sensors", "title": "Temperature sensors", "rows_key": null, "group": "system"}, {"id": "version", "title": "Component versions", "rows_key": null, "group": "system"}, {"id": "ftl", "title": "FTL process", "rows_key": null, "group": "system"}, {"id": "database", "title": "Database information", "rows_key": null, "group": "system"}, {"id": "metrics", "title": "DNS cache and operational metrics", "rows_key": null, "group": "system"}, {"id": "messages", "title": "Diagnostic messages", "rows_key": "messages", "group": "system"}, {"id": "padd", "title": "PADD complete summary", "rows_key": null, "group": "system"}, {"id": "log_ftl", "title": "FTL log", "rows_key": "log", "group": "logs"}, {"id": "log_dnsmasq", "title": "DNS log", "rows_key": "log", "group": "logs"}, {"id": "log_webserver", "title": "Web server log", "rows_key": "log", "group": "logs"}, {"id": "endpoints", "title": "Server API capabilities", "rows_key": null, "group": "system"}, {"id": "search", "title": "Domain list lookup", "rows_key": null, "group": "domains"}];
let catalog=DEFAULT_CATALOG, detailResource='queries', detailPage=0, detailRequest=0, lastDetailPage='', detailViews=new Map();
const advancedPages=['domains','queries','clients','dns','network','rules','history','system','logs','explorer'];
const defaults={domains:'top_blocked',queries:'queries',clients:'top_clients',dns:'upstreams',network:'devices',rules:'lists',history:'db_history',system:'system',logs:'log_ftl',explorer:'summary'};
function isAdvanced(){return advancedPages.includes(page);}
function navigate(next,resource){
 if(!titles[next])return;
 page=next;location.hash=next;applyPage();
 if(typeof enterMonitorPage==='function')enterMonitorPage(next);
 if(next==='infrastructure'&&typeof loadInfrastructure==='function')loadInfrastructure(true);
 if(next==='maintenance'&&typeof loadMaintenance==='function')loadMaintenance(true);
 if(next==='compare'){selectPair('compareSource','compareTarget');selectPair('syncSource','syncTarget');}
 if(next==='settings'&&typeof loadSMTP==='function')loadSMTP();
 if(isAdvanced()){
  if(resource||lastDetailPage!==page){detailResource=resource||defaults[page];detailPage=0;lastDetailPage=page;fillResourceSelect();}
  configureDetailControls();loadDetail();
 }
}
async function loadCatalog(){
 try{const response=await fetch('/api/resources');if(response.ok){const result=await response.json();if(Array.isArray(result.resources))catalog=result.resources;}}
 catch(error){$('notice').textContent='Could not load the API catalog. Built-in sources are still available.';}
 fillResourceSelect();
}
function fillResourceSelect(){
 const group={queries:'activity',clients:'clients'}[page]||page;
 const available=page==='explorer'?catalog:catalog.filter(x=>x.group===group||(page==='queries'&&x.id==='queries'));
 const list=available.length?available:catalog;
 if(!list.some(x=>x.id===detailResource))detailResource=list[0].id;
 $('resourceSelect').innerHTML=list.map(x=>`<option value="${escapeHTML(x.id)}">${escapeHTML(x.title)}</option>`).join('');
 $('resourceSelect').value=detailResource;
 $('explorerHeading').textContent=catalog.find(x=>x.id===detailResource)?.title||'Explore Pi-hole data';
}
function localDate(date){const d=new Date(date.getTime()-date.getTimezoneOffset()*60000);return d.toISOString().slice(0,16);}
function configureDetailControls(){
 $('detailAuto').disabled=!liveResources.has(detailResource);
 $('detailAutoLabel').textContent=liveResources.has(detailResource)?'Auto-refresh ('+(fastResources.has(detailResource)?'5s':'15s')+')':'Manual refresh only';
 const queries=detailResource==='queries',historical=detailResource.startsWith('db_'),lookup=detailResource==='search';
 if(historical&&!$('dateFrom').value&&!$('dateUntil').value){$('dateFrom').value=localDate(new Date(Date.now()-86400000));$('dateUntil').value=localDate(new Date());}
 $('queryFilters').classList.toggle('hidden',!queries);
 $('dateFilters').classList.toggle('hidden',!(queries||historical));
 $('lookupForm').classList.toggle('hidden',!lookup);
 $('logFilters').classList.toggle('hidden',!detailResource.startsWith('log_'));
 $('queryPager').classList.toggle('hidden',!queries);
 $('queryPrev').disabled=detailPage===0;
 $('queryPageLabel').textContent=`Page ${detailPage+1} · ${$('queryLength').value} results per server`;
 $('explorerHeading').textContent=catalog.find(x=>x.id===detailResource)?.title||'Explore Pi-hole data';
 $('resourceNote').textContent=queries?'Each server has independent pagination. Times are local. Domain wildcards are supported. Select on-disk history for older records; retention and privacy settings apply.':historical?'Historical data comes directly from each Pi-hole database. A maximum 31-day interval keeps requests bounded. This does not create a new archive.':detailResource==='upstreams'?'These are the upstream statistics reported by Pi-hole, including its cache and local answers. They do not directly monitor the Unbound process.':detailResource==='devices'?'Shows up to 500 devices and 10 addresses per device. Counts and names depend on what each Pi-hole has observed.':detailResource.startsWith('log_')?'Current log data is loaded on demand. Read the response fields for the continuation ID; large responses may require checking the full log in Pi-hole.':detailResource==='search'?'Look up which configured rules and subscribed lists match a domain. This reads Pi-hole’s list search; it does not make a live DNS query.':'Click a row to inspect every field. Search and sorting apply to the data loaded below. Expand the full API response for all fields and metadata.';
 const s=data();
 const old=$('detailServer').value;
 $('detailServer').innerHTML='<option value="all">All Pi-holes</option>'+serverOptions();
 $('detailServer').value=old==='all'||(old!==''&&Number(old)<serverChoices().length)?old:'all';
}
function detailParams(){
 const result={};
 if(detailResource==='queries'){
  const mapping={qDomain:'domain',qClient:'client_ip',qType:'type',qStatus:'status',qReply:'reply',qUpstream:'upstream',qClientName:'client_name',qDnssec:'dnssec'};
  Object.entries(mapping).forEach(([id,key])=>{if($(id).value.trim())result[key]=$(id).value.trim();});
  result.start=String(detailPage*Number($('queryLength').value));result.length=$('queryLength').value;result.disk=String($('qDisk').checked);
 }
 if(detailResource==='queries'||detailResource.startsWith('db_')){
  for(const [id,key] of [['dateFrom','from'],['dateUntil','until']]){
   if($(id).value){const t=new Date($(id).value).getTime()/1000;if(!Number.isFinite(t))throw Error('Choose a valid date range.');result[key]=String(t);}
  }
 }
 if(detailResource.startsWith('log_')&&$('logCursor').value)result.nextID=$('logCursor').value;
 if(detailResource==='search')result.domain=$('lookupDomain').value.trim();
 return result;
}
const fastResources=new Set(['queries','log_ftl','log_dnsmasq','log_webserver']);
const liveResources=new Set([...fastResources,'summary','top_allowed','top_blocked','recent_blocked','top_clients','blocked_clients','query_types','upstreams','history','client_history','blocking','system','ftl','metrics','padd','sensors','messages','devices']);
let lastAutoDetail=0;
function canAutoDetail(){
 return live&&isAdvanced()&&liveResources.has(detailResource)&&$('detailAuto').checked&&!document.hidden&&!$('rowDialog').open&&!$('loadData').disabled&&
 !(detailResource==='queries'&&(detailPage>0||$('dateUntil').value||$('qDisk').checked))&&
 !(detailResource.startsWith('log_')&&$('logCursor').value)&&
 !document.activeElement?.closest?.('#explorer input:not([type=checkbox]), #explorer select, #explorer [data-row]');
}
async function loadDetail(automatic=false){
 if(!isAdvanced())return;
 const ticket=++detailRequest,resource=detailResource;lastAutoDetail=Date.now();
 const background=automatic===true;
 configureDetailControls();
 let params;try{params=detailParams();}catch(error){$('dataResults').textContent=error.message;return;}
 if(resource==='search'&&!params.domain){$('dataResults').innerHTML='<article class="panel empty">Enter a domain above to find matching lists and rules.</article>';return;}
 if(!demo&&!state.configured){$('dataResults').innerHTML='<article class="panel empty">Connect your Pi-holes in Connection settings first.</article>';return;}
 const selectedServer=$('detailServer').value,indices=selectedServer==='all'?serverChoices().map((_,i)=>i):[Number(selectedServer)];
 if(!background)$('dataResults').innerHTML='<div class="panel loading">Loading '+escapeHTML(catalog.find(x=>x.id===resource)?.title||resource)+'…</div>';
 $('loadData').disabled=true;
 const results=await Promise.all(indices.map(async index=>{
  try{
   if(demo)return {index,...demoResource(resource,index,params)};
   const response=await fetch('/api/data?'+new URLSearchParams({server:String(index),resource,...params}));
   const payload=await response.json();
   if(!response.ok)return {index,error:payload.error||'Unable to load data.',unavailable:payload.unavailable};
   return {index,...payload};
  }catch(error){return {index,error:error.message||'Connection failed.'};}
 }));
 if(ticket!==detailRequest)return;
 $('loadData').disabled=false;
 if(background&&(!live||!$('detailAuto').checked||!isAdvanced()||document.activeElement?.closest?.('#explorer input:not([type=checkbox]), #explorer select, #explorer [data-row]')||$('rowDialog').open||document.hidden))return;
 const previous=background?new Map([...detailViews].map(([id,view])=>[id,{...view,expanded:$(id)?.querySelector('details')?.open,scroll:$(id)?.querySelector('.data-table-wrap')?.scrollTop||0}])):new Map();
 detailViews.clear();
 $('dataResults').innerHTML=results.map(result=>{
  const id='result-'+result.index,name=result.server||data().servers[result.index]?.name||config[result.index]?.name||('Pi-hole '+(result.index+1));
  if(result.error)return `<article class="panel data-panel"><h3>${escapeHTML(name)}</h3><p class="data-error">${escapeHTML(result.error)}</p><p>Unavailable on this server, restricted by its settings, or not supported by its Pi-hole version. Other sources remain available.</p></article>`;
  const rows=extractRows(result.data,resource);
  const prior=previous.get(id);detailViews.set(id,{result,rows,sort:prior?.sort||null,direction:prior?.direction||1,search:prior?.search||'',localPage:prior?.localPage||0});
  return `<article class="panel data-panel" id="${id}"><div class="panel-heading"><div><h3>${escapeHTML(name)}</h3><p>${escapeHTML(catalog.find(x=>x.id===resource)?.title||resource)} · ${demo?'Sample data':'Fetched '+new Date(result.fetched_at*1000).toLocaleTimeString()}</p></div><span class="badge">${num(rows.length)} RECORDS LOADED</span></div><div class="data-toolbar"><input type="search" data-table-search="${id}" value="${escapeHTML(prior?.search||'')}" placeholder="Search loaded records…" aria-label="Search ${escapeHTML(name)} records"><button class="button" data-export="${id}">Export loaded CSV ↓</button><span class="data-meta">${result.data?.recordsFiltered!==undefined?num(result.data.recordsFiltered)+' matching queries on server':''}</span></div><div class="table-output"></div><details ${prior?.expanded?'open':''}><summary>Full API response · all fields</summary><pre>${escapeHTML(JSON.stringify(result.data,null,2))}</pre></details></article>`;
 }).join('');
 detailViews.forEach((_,id)=>{renderTable(id);const wrap=$(id)?.querySelector('.data-table-wrap');if(wrap&&previous.has(id))wrap.scrollTop=previous.get(id).scroll;});
 if(resource==='queries'){
  $('queryNext').disabled=results.every(r=>r.error||(r.data?.queries?.length||0)<Number($('queryLength').value));
 }
}
function extractRows(payload,resource){
 const key=catalog.find(x=>x.id===resource)?.rows_key;
 let rows=key?payload?.[key]:null;
 if(!Array.isArray(rows)&&Array.isArray(payload))rows=payload;
 if(!Array.isArray(rows)&&payload&&typeof payload==='object'){
  const list=Object.entries(payload).find(([k,v])=>Array.isArray(v)&&k!=='took');
  if(list)rows=list[1];
 }
 if(Array.isArray(rows))return rows.map(x=>x!==null&&typeof x==='object'?x:{value:x});
 // Preserve every scalar in nested system/config responses without assuming a version-specific schema.
 const flat=[];
 function walk(value,path,depth){
  if(depth>15)return;
  if(value!==null&&typeof value==='object'){
   const entries=Object.entries(value);
   if(!entries.length)flat.push({field:path,value:Array.isArray(value)?'[]':'{}'});
   entries.forEach(([k,v])=>{if(k!=='took')walk(v,path?path+'.'+k:k,depth+1);});
  }else flat.push({field:path,value});
 }
 walk(payload,'',0);return flat;
}
function cellValue(row,key){return key.split('.').reduce((v,k)=>v?.[k],row);}
function displayCell(value,key){
 if(value===null||value===undefined)return '—';
 if(typeof value==='object')return JSON.stringify(value);
 if(typeof value==='boolean')return value?'Yes':'No';
 if(['time','timestamp','lastSeen','lastQuery','firstSeen','date_added','date_modified','date_updated','expires'].includes(key.split('.').pop())&&Number(value)>1000000000)return new Date(Number(value)*1000).toLocaleString();
 if(typeof value==='number'&&['system','host','sensors','ftl','database','metrics','padd'].includes(detailResource))return readableMetric(value,key);
 return String(value);
}
function columnsFor(rows){
 if(detailResource==='queries'&&rows.length)return ['time','domain','client.ip','client.name','type','status','reply.type','reply.time','dnssec','upstream'];
 const keys=[...new Set(rows.flatMap(x=>Object.keys(x)))];
 const priority=['domain','ip','name','address','field','value','count','type','kind','enabled','status','timestamp','total','blocked'];
 return [...priority.filter(k=>keys.includes(k)),...keys.filter(k=>!priority.includes(k))];
}
function filteredRows(view){
 let rows=view.rows.map((row,index)=>({row,index}));
 if(view.search){const needle=view.search.toLowerCase();rows=rows.filter(({row})=>JSON.stringify(row).toLowerCase().includes(needle));}
 if(view.sort)rows.sort((a,b)=>{const av=cellValue(a.row,view.sort),bv=cellValue(b.row,view.sort);return view.direction*(typeof av==='number'&&typeof bv==='number'?av-bv:String(av??'').localeCompare(String(bv??''),undefined,{numeric:true}));});
 return rows;
}
function renderTable(id){
 const view=detailViews.get(id),container=$(id)?.querySelector('.table-output');if(!view||!container)return;
 const rows=filteredRows(view),columns=columnsFor(view.rows),size=50;
 view.localPage=Math.min(view.localPage,Math.max(0,Math.ceil(rows.length/size)-1));
 const visible=rows.slice(view.localPage*size,(view.localPage+1)*size);
 if(!rows.length){container.innerHTML='<div class="empty">No matching records. Privacy settings, retention, or an empty configuration may explain this.</div>';return;}
 container.innerHTML=`<div class="data-table-wrap"><table class="data-table"><thead><tr>${columns.map(key=>`<th><button data-sort="${escapeHTML(key)}" data-table="${id}">${escapeHTML(key.replaceAll('_',' '))} ${view.sort===key?(view.direction===1?'↑':'↓'):'↕'}</button></th>`).join('')}</tr></thead><tbody>${visible.map(({row,index})=>`<tr data-row="${index}" data-table="${id}" tabindex="0" aria-label="View record details">${columns.map(key=>{const raw=cellValue(row,key),text=displayCell(raw,key==='value'&&row.field?row.field:key);return `<td title="${escapeHTML(typeof raw==='number'?String(raw):text)}">${escapeHTML(text)}</td>`;}).join('')}</tr>`).join('')}</tbody></table></div><div class="data-pager"><span class="data-meta">${num(view.localPage*size+1)}–${num(Math.min((view.localPage+1)*size,rows.length))} of ${num(rows.length)} loaded records · click any row</span><div><button class="button" data-local-page="-1" data-table="${id}" ${view.localPage===0?'disabled':''}>←</button> <button class="button" data-local-page="1" data-table="${id}" ${(view.localPage+1)*size>=rows.length?'disabled':''}>→</button></div></div>`;
}
function showRecord(row){
 $('rowJson').textContent=JSON.stringify(row,null,2);
 const domain=typeof row.domain==='string'?row.domain:null,ip=row.client?.ip||row.ip;
 $('rowActions').innerHTML=(domain?`<button class="button" data-record-domain="${escapeHTML(domain)}">Queries for this domain →</button><button class="button" data-lookup-domain="${escapeHTML(domain)}">Find matching lists →</button>`:'')+(typeof ip==='string'?`<button class="button" data-record-client="${escapeHTML(ip)}">Queries from this client →</button>`:'');
 $('rowDialog').showModal();
}
function csvCell(value){let text=value===undefined||value===null?'':typeof value==='object'?JSON.stringify(value):String(value);if(/^[\s]*[=+\-@\t\r]/.test(text))text="'"+text;return '"'+text.replaceAll('"','""')+'"';}
function exportTable(id){
 const view=detailViews.get(id);if(!view)return;
 const rows=filteredRows(view).map(x=>x.row),columns=columnsFor(rows);
 const csv=[columns.map(csvCell).join(','),...rows.map(row=>columns.map(key=>csvCell(cellValue(row,key))).join(','))].join('\r\n');
 const blob=new Blob(['\ufeff'+csv],{type:'text/csv;charset=utf-8'}),url=URL.createObjectURL(blob),anchor=document.createElement('a');
 anchor.href=url;anchor.download='twinhole-'+detailResource+'-server'+(view.result.index+1)+'.csv';anchor.click();setTimeout(()=>URL.revokeObjectURL(url),1000);
}
function queryDrill(domain,client,status){
 $('queryFilters').reset();$('dateFrom').value='';$('dateUntil').value='';
 $('qDomain').value=domain||'';$('qClient').value=client||'';$('qStatus').value=status||'';detailPage=0;
 $('rowDialog').close();navigate('queries','queries');
}
function initExplorer(){
 $('dateFrom').value='';$('dateUntil').value='';
 $('resourceSelect').addEventListener('change',()=>{detailResource=$('resourceSelect').value;detailPage=0;configureDetailControls();loadDetail();});
 $('detailServer').addEventListener('change',()=>{detailPage=0;loadDetail();});
 $('loadData').addEventListener('click',loadDetail);
 $('queryFilters').addEventListener('submit',e=>{e.preventDefault();detailPage=0;loadDetail();});
 $('lookupForm').addEventListener('submit',e=>{e.preventDefault();loadDetail();});
 $('resetQuery').addEventListener('click',()=>{$('queryFilters').reset();$('dateFrom').value='';$('dateUntil').value='';detailPage=0;loadDetail();});
 $('queryLength').addEventListener('change',()=>{detailPage=0;loadDetail();});
 $('queryPrev').addEventListener('click',()=>{detailPage=Math.max(0,detailPage-1);loadDetail();});
 $('queryNext').addEventListener('click',()=>{detailPage++;loadDetail();});
 $('closeDialog').addEventListener('click',()=>$('rowDialog').close());
 document.addEventListener('click',e=>{
  const button=e.target.closest('button'),row=e.target.closest('[data-row]');
  if(row){const view=detailViews.get(row.dataset.table);if(view)showRecord(view.rows[Number(row.dataset.row)]);return;}
  if(!button)return;
  if(button.dataset.drill){const kind=button.dataset.drill;if(kind==='blocked')navigate('explorer','top_blocked');else queryDrill('','',kind==='cache'?'CACHE':'');}
  if(button.dataset.serverDetail){const index=data().servers.findIndex(x=>x.url===button.dataset.serverDetail);$('detailServer').value=String(Math.max(0,index));navigate('system','system');}
  if(button.dataset.domain)queryDrill(button.dataset.domain);
  if(button.dataset.recordDomain)queryDrill(button.dataset.recordDomain);
  if(button.dataset.recordClient)queryDrill('',button.dataset.recordClient);
  if(button.dataset.lookupDomain){$('lookupDomain').value=button.dataset.lookupDomain;$('rowDialog').close();navigate('explorer','search');}
  if(button.dataset.sort){const view=detailViews.get(button.dataset.table);view.direction=view.sort===button.dataset.sort?-view.direction:1;view.sort=button.dataset.sort;renderTable(button.dataset.table);}
  if(button.dataset.localPage){const view=detailViews.get(button.dataset.table);view.localPage+=Number(button.dataset.localPage);renderTable(button.dataset.table);}
  if(button.dataset.export)exportTable(button.dataset.export);
 });
 document.addEventListener('keydown',e=>{const row=e.target.closest('[data-row]');if(row&&(e.key==='Enter'||e.key===' ')){e.preventDefault();showRecord(detailViews.get(row.dataset.table).rows[Number(row.dataset.row)]);}});
 document.addEventListener('input',e=>{if(e.target.dataset.tableSearch){const id=e.target.dataset.tableSearch,view=detailViews.get(id);view.search=e.target.value;view.localPage=0;renderTable(id);}});
 window.addEventListener('hashchange',()=>{const route=location.hash.slice(1);if(titles[route]&&page!==route)navigate(route);});
 setInterval(()=>{if(canAutoDetail()&&Date.now()-lastAutoDetail>=(fastResources.has(detailResource)?5000:15000))loadDetail(true);},1000);
}
function demoResource(resource,index,params){
 const s=demoState().servers[index],now=Date.now()/1000;
 let value;
 if(resource==='queries')value={recordsTotal:2500,recordsFiltered:2500,queries:Array.from({length:Number(params.length)||50},(_,j)=>({id:5000-Number(params.start||0)-j,time:now-j*37,type:j%3?'A':'AAAA',domain:params.domain||['video.example','ads.example','cloud.example'][j%3],status:params.status||(j%3?'FORWARDED':'GRAVITY'),client:{ip:params.client_ip||'192.0.2.'+(10+j%4),name:'demo-device-'+j%4},reply:{type:j%3?'IP':'NXDOMAIN',time:.012},dnssec:'INSECURE',upstream:'127.0.0.1#5335',list_id:j%3?-1:2}))};
 else if(resource==='top_clients'||resource==='blocked_clients')value={clients:[{ip:'192.0.2.10',name:'demo-phone',count:4500},{ip:'192.0.2.11',name:'demo-desktop',count:3200}]};
 else if(resource==='devices')value={devices:[{id:1,hwaddr:'00:00:5e:00:53:01',interface:'eth0',firstSeen:now-86400,lastQuery:now,numQueries:4500,macVendor:'Demo device',ips:[{ip:'192.0.2.10',name:'demo-phone',lastSeen:now}]}]};
 else if(resource==='upstreams'||resource==='db_upstreams')value={upstreams:[{ip:'127.0.0.1',name:'Unbound (sample)',port:5335,count:15000,statistics:{response:0.012,variance:0.002}},{ip:'cache',name:'cache',count:9000},{ip:'blocklist',name:'blocklist',count:4000}]};
 else if(resource==='query_types'||resource==='db_query_types')value={types:{A:18000,AAAA:9000,HTTPS:2000,PTR:500}};
 else if(resource==='db_history')value=s.history;
 else if(resource==='db_summary')value={sum_queries:120000,sum_blocked:29000};
 else if(resource==='lists')value={lists:[{id:1,address:'https://blocklist.example/domains.txt',type:'block',enabled:true,number:324192,invalid_domains:0,status:1,groups:[0],comment:'Sample list'}]};
 else if(resource==='domains')value={domains:[{id:1,domain:'ads.example',type:'deny',kind:'exact',enabled:true,groups:[0],comment:'Sample rule'}]};
 else if(resource==='groups')value={groups:[{id:0,name:'Default',enabled:true,description:'Default group'}]};
 else if(resource==='clients')value={clients:[{id:1,client:'192.0.2.10',comment:'Sample phone',groups:[0]}]};
 else if(resource==='leases')value={leases:[{ip:'192.0.2.10',name:'demo-phone',hwaddr:'00:00:5e:00:53:01',expires:now+3600}]};
 else if(resource==='search')value={search:{domains:[{domain:params.domain,type:'deny',kind:'exact',enabled:true}],gravity:[{domain:params.domain,address:'https://blocklist.example/domains.txt'}],results:{total:2}}};
 else if(resource.startsWith('log_'))value={log:['Sample log entry: resolver started','Sample log entry: query A video.example from 192.0.2.10'],nextID:2};
 else if(resource==='messages')value={messages:[{id:1,type:'INFO',timestamp:now,message:'Sample diagnostic message'}]};
 else if(resource==='version')value={version:{core:{local:{version:'v6.x (demo)'}},web:{local:{version:'v6.x (demo)'}},ftl:{local:{version:'v6.x (demo)'}}}};
 else if(['system','host','sensors','ftl','database','metrics','padd'].includes(resource))value={system:{uptime:91234,load:{raw:[.1,.2,.15]},memory:{ram:{total:4096000000,used:1024000000}},cpu:{nprocs:4}},sensors:{cpu_temperature:44.5},cache:{size:10000,inserted:1532,evicted:12},demo:true};
 else value=s[resource]||{note:'Sample data for '+resource,available:true};
 return {data:value,server:s.name,fetched_at:now};
}
