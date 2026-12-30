'use strict';
(()=>{
 const el=id=>document.getElementById(id);
 let profile=null;
 const api=async(path,p)=>{const r=await fetch(path,p===undefined?{}:{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(p)});if(r.status===401){if(el('otpRecovery')?.classList.contains('hidden'))location.replace('/login');throw Error('Sign in again.');}const d=await r.json();if(!r.ok)throw Error(d.error||'Request failed.');return d;};
 const form=e=>Object.fromEntries(new FormData(e.target));const status=t=>el('profileStatus').textContent=t;
 const wrap=fn=>async e=>{e.preventDefault();status('');try{await fn(e);}catch(e){status(e.message);}};
 function renderUsers(users){const box=el('userList');box.replaceChildren();users.forEach(u=>{const row=document.createElement('div');row.className='user-row';const label=document.createElement('span');label.textContent=u.username+' · '+u.role+(u.otp_enabled?' · 2FA':'')+(u.legacy?' · legacy':'');row.append(label);if(u.managed&&u.username!==profile.username){const b=document.createElement('button');b.type='button';b.className='button';b.textContent='Remove';b.onclick=async()=>{if(!confirm('Remove '+u.username+'? Existing sessions will end.'))return;if(!el('userCreate').elements.current.value){status('Enter your current password in the user management form before removing a user.');return;}try{const p=el('userCreate').elements.current.value;renderUsers((await api('/api/accounts/remove',{username:u.username,current:p})).users);el('userCreate').elements.current.value='';status('User removed.');}catch(e){status(e.message);}};row.append(b);}box.append(row);});}
 async function open(){profile=await api('/api/profile');el('profileIdentity').textContent=profile.username+' · '+profile.role;el('otpState').textContent=profile.otp_enabled?'Authenticator enabled':'Authenticator not enabled';el('otpAction').textContent=profile.otp_enabled?'Disable 2FA':'Set up authenticator';el('profileAdmin').classList.toggle('hidden',profile.role!=='admin');el('profileDialog').showModal();if(profile.role==='admin')renderUsers((await api('/api/accounts')).users);}
 if(location.protocol==='file:'||!el('profileButton'))return;
 api('/api/profile').then(p=>{profile=p;el('profileButton').textContent=p.username+' ▾';el('profileButton').classList.remove('hidden');}).catch(()=>{});
 el('profileButton').onclick=wrap(open);el('profileClose').onclick=()=>el('profileDialog').close();
 el('profilePassword').onsubmit=wrap(async e=>{await api('/api/profile/password',form(e));location.replace('/login');});
 el('userCreate').onsubmit=wrap(async e=>{renderUsers((await api('/api/accounts/create',form(e))).users);e.target.reset();status('User created.');});
 el('profileOtp').onsubmit=wrap(async e=>{const p=form(e);if(profile.otp_enabled){await api('/api/profile/otp-disable',p);location.replace('/login');}else{const d=await api('/api/profile/otp-begin',p);el('otpSecret').textContent=d.secret;el('otpEnrollment').classList.remove('hidden');e.target.reset();}});
 el('otpConfirm').onsubmit=wrap(async e=>{const d=await api('/api/profile/otp-confirm',form(e));el('otpCodes').textContent=d.recovery_codes.join('\n');el('otpRecovery').classList.remove('hidden');el('otpEnrollment').classList.add('hidden');el('profileOtp').classList.add('hidden');el('profileLogout').textContent='Return to sign in';el('profileLogout').onclick=()=>location.replace('/login');status('2FA enabled. Save the recovery codes now.');});
 el('profileLogout').onclick=wrap(async()=>{await api('/api/profile/logout',{});location.replace('/login');});
})();
