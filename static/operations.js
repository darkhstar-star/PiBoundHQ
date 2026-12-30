'use strict';
(()=>{
const el=id=>document.getElementById(id);
if(!el('opsSummary')||location.protocol==='file:')return;
const call=async(p)=>{const r=await fetch('/api/operations',p===undefined?{}:{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(p)});const d=await r.json();if(!r.ok)throw Error(d.error||'Monitoring request failed.');return d;};
const status=t=>el('opsStatus').textContent=t;
const add=(parent,tag,text)=>{const n=document.createElement(tag);n.textContent=text;parent.append(n);return n;};
async function refresh(settings=false){
 if(typeof demo!=='undefined'&&demo){el('opsSummary').textContent='Demo mode — no active monitoring.';return;}
 try{const d=await call();const summary=el('opsSummary');summary.replaceChildren();
 add(summary,'p','Availability uses observed samples; gaps and planned maintenance are excluded. Heartbeat: '+(d.heartbeat_ok===null?'not configured':d.heartbeat_ok?'delivered':'failed'));
 for(const s of d.servers){const row=document.createElement('div');row.className='ops-row';summary.append(row);add(row,'h3',s.name);add(row,'p',Object.entries(s.checks).map(([k,v])=>k.replaceAll('_',' ')+': '+v).join(' · '));add(row,'p',Object.entries(s.hardware).map(([k,v])=>k+': '+(v===null?'unavailable':v+(k==='temperature'?'°C':'%'))).join(' · '));
 for(const days of ['1','7','30']){const values=s.uptime[days]||{};add(row,'p',days+' day: '+(Object.entries(values).map(([k,v])=>k+' '+v.percent+'% ('+v.samples+' samples)').join(' · ')||'No samples'));}
 if(s.maintenance_until>Date.now()/1000)add(row,'p','Maintenance until '+new Date(s.maintenance_until*1000).toLocaleString());
 if(d.settings){const f=document.createElement('form');f.className='monitor-controls';row.append(f);for(const family of ['ipv4','ipv6']){const l=add(f,'label',family.toUpperCase()+' listener');const input=document.createElement('input');input.name=family;input.value=d.settings.targets?.[s.url]?.[family]||s.targets[family]||'';input.placeholder='Optional private IP#port';l.append(input);}const m=add(f,'label','Maintenance');const select=document.createElement('select');select.name='minutes';m.append(select);for(const [v,t] of [['','Keep window'],['0','End maintenance'],['30','30 minutes'],['60','1 hour'],['120','2 hours'],['1440','24 hours']]){const op=add(select,'option',t);op.value=v;}const b=add(f,'button','Save server checks');b.className='button';f.onsubmit=async e=>{e.preventDefault();const p=Object.fromEntries(new FormData(f));const payload={server:s.url,ipv4:p.ipv4,ipv6:p.ipv6};if(p.minutes!=='')payload.maintenance_minutes=Number(p.minutes);try{await call(payload);status('Saved. Checks update next monitoring round.');}catch(e){status(e.message);}};}
 }
 if(!d.servers.length)add(summary,'p','Waiting for the first monitoring round.');
 if(settings&&d.settings){el('opsRecursion').checked=d.settings.recursion;el('opsTemp').value=d.settings.temperature;el('opsRam').value=d.settings.ram;el('opsDisk').value=d.settings.disk;el('opsHeartbeat').placeholder=d.settings.has_heartbeat?'Saved — leave blank to retain':'HTTPS push URL';}
 }catch(e){status(e.message);}
}
el('opsRefresh').onclick=()=>refresh(true);el('opsSettings').onsubmit=async e=>{e.preventDefault();if(typeof demo!=='undefined'&&demo)return;try{await call({recursion:el('opsRecursion').checked,temperature:Number(el('opsTemp').value),ram:Number(el('opsRam').value),disk:Number(el('opsDisk').value),heartbeat:el('opsHeartbeat').value,clear_heartbeat:el('opsClearHeartbeat').checked});el('opsHeartbeat').value='';el('opsClearHeartbeat').checked=false;status('Saved.');await refresh(true);}catch(e){status(e.message);}};
document.querySelectorAll('[data-page="infrastructure"]').forEach(b=>b.addEventListener('click',()=>refresh(true)));
if(location.hash==='#infrastructure')refresh(true);
})();
