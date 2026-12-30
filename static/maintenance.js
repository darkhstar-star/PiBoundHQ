'use strict';
let maintState=null,maintLoading=false,maintSubmitting=false,maintSelectionSignature='';
const MAINT_LABELS={gravity:'Update Gravity',restart:'Restart DNS service',pause:'Temporarily pause blocking',enable:'Enable blocking',flush_logs:'Clear query logs'};
function maintSelected(){return Array.from($('maintTargets').querySelectorAll('input:checked')).map(e=>Number(e.value));}
function maintTargets(force=false){
 const choices=serverChoices(),signature=JSON.stringify(choices.map(c=>[c.url,c.name]));
 if(force||signature!==maintSelectionSignature){maintSelectionSignature=signature;$('maintTargets').innerHTML=choices.map((c,i)=>'<label><input type="checkbox" value="'+i+'" '+(choices.length===1?'checked':'')+'>'+escapeHTML(c.name)+'</label>').join('')||'<p>Connect at least one Pi-hole in Settings.</p>';$('maintTargets').querySelectorAll('input').forEach(e=>e.onchange=maintControls);}
}
function maintControls(){
 const action=$('maintAction').value,selected=maintSelected(),single=serverChoices().length===1,disruptive=['gravity','restart'].includes(action);
 $('maintDurationLabel').classList.toggle('hidden',action!=='pause');$('maintSingleLabel').classList.toggle('hidden',!single||!disruptive);
 $('maintHint').textContent=disruptive?'Updates and restarts can interrupt DNS. For multiple servers, a different configured DNS listener must pass a live test before every target, and the target must recover before continuing. For one server, acknowledge potential downtime.':action==='pause'?'A fixed-duration pause temporarily stops ad blocking on the selected servers.':action==='flush_logs'?'Permanently deletes Pi-hole query history (scope depends on Pi-hole version). Requires separate permission and one target.':'Turns Pi-hole blocking back on.';
 document.querySelectorAll('[data-maint-action]').forEach(b=>{const selected=b.dataset.maintAction===action;b.classList.toggle('selected',selected);b.setAttribute('aria-pressed',String(selected));b.disabled=b.dataset.maintAction==='flush_logs'&&!maintState?.logs_enabled;});
 if(!selected.length)$('maintHint').textContent='Select at least one Pi-hole above. '+$('maintHint').textContent;
 $('maintStart').disabled=demo||!maintState?.enabled||maintState?.busy||maintSubmitting||selected.length===0||(single&&disruptive&&!$('maintSingle').checked)||(action==='flush_logs'&&(!maintState?.logs_enabled||selected.length!==1));
}
function renderMaintenance(force=false){
 maintTargets(force);const choices=serverChoices();
 $('maintPermission').textContent=demo?'Demo mode — no actions are sent.':!maintState?'Unable to read maintenance permissions.':maintState.enabled?'Maintenance enabled. All actions require confirmation; no automatic maintenance.':'Read-only mode. To permit maintenance set TWINHOLE_ENABLE_MAINTENANCE: "1" under the existing PiBoundHQ environment, then recreate the container.';
 $('maintServerCards').innerHTML=choices.map(c=>{const s=data().servers.find(x=>x.url===c.url);return '<article class="health-card"><h3>'+escapeHTML(c.name)+'</h3>'+statusPill(monitorHealth(s))+'<p>'+escapeHTML(c.dns_target?'DNS: '+c.dns_target:'Configure direct DNS listener in Settings')+'</p></article>';}).join('');
 $('maintHistory').innerHTML=(maintState?.jobs||[]).map(r=>'<article class="compare-card"><div class="panel-heading"><h3>'+escapeHTML(MAINT_LABELS[r.action]||r.action)+'</h3>'+ipill(r.status)+'</div><p>'+escapeHTML(fmtTime(r.ts))+' · '+escapeHTML(r.targets.join(', '))+'</p><p>'+escapeHTML(r.message)+'</p>'+infraTable(['Pi-hole','Status','Details'],r.steps.map(s=>[escapeHTML(s.name),escapeHTML(s.status),escapeHTML(s.message)]))+'</article>').join('')||'<div class="empty">No maintenance jobs yet.</div>';
 maintControls();
}
async function loadMaintenance(force=false){
 if(maintLoading)return;if(demo){maintState={enabled:false,jobs:[]};renderMaintenance(force);return;}maintLoading=true;
 try{const r=await fetch('/api/maintenance');const d=await r.json();if(!r.ok)throw Error(d.error||'Maintenance unavailable.');maintState=d;renderMaintenance(force);}
 catch(e){maintState=null;$('maintStatus').textContent=e.message;renderMaintenance(force);}
 finally{maintLoading=false;}
}
function initMaintenance(){
 document.querySelectorAll('[data-maint-action]').forEach(b=>b.onclick=()=>{$('maintAction').value=b.dataset.maintAction;maintControls();});$('maintSingle').onchange=maintControls;$('maintRefresh').onclick=()=>loadMaintenance();
 $('maintForm').onsubmit=async e=>{e.preventDefault();maintControls();if($('maintStart').disabled)return;const action=$('maintAction').value,targets=maintSelected(),choices=serverChoices(),names=targets.map(i=>choices[i].name).join(', ');
 if(action==='flush_logs'){if(prompt('Permanently clear query logs on '+names+'? Type FLUSH_LOGS to confirm.')!=='FLUSH_LOGS')return;}
 else if(!confirm(MAINT_LABELS[action]+' on '+names+'? '+(['gravity','restart'].includes(action)?'DNS may be briefly interrupted; PiBoundHQ checks each server before proceeding.':'This changes blocking state.')))return;
 maintSubmitting=true;maintControls();$('maintStatus').textContent='Starting maintenance…';
 try{const r=await fetch('/api/maintenance/start',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({action,targets,urls:targets.map(i=>choices[i].url),seconds:Number($('maintDuration').value),single_outage:$('maintSingle').checked,confirm:action.toUpperCase()})});const d=await r.json();if(!r.ok)throw Error(d.error||'Maintenance was not started.');$('maintStatus').textContent='Job started. Follow progress in Maintenance activity.';await loadMaintenance();}
 catch(e){$('maintStatus').textContent=e.message;}
 finally{maintSubmitting=false;maintControls();}
 };
 setInterval(()=>{if(page==='maintenance'&&!document.hidden)loadMaintenance();},4000);
}
