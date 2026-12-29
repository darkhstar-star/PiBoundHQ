'use strict';
const byId=id=>document.getElementById(id);
byId('setupForm').addEventListener('submit',async e=>{
 e.preventDefault();const password=byId('setupPassword').value,confirmation=byId('setupConfirm').value;
 if(password!==confirmation){byId('setupStatus').textContent='Passwords do not match.';return;}
 byId('setupSubmit').disabled=true;byId('setupStatus').textContent='Creating administrator…';
 try{const r=await fetch('/api/setup',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({code:byId('setupCode').value.trim(),password,confirmation})});const d=await r.json();if(!r.ok)throw Error(d.error||'Setup failed.');byId('setupForm').reset();byId('setupStatus').textContent='Account created. Sign in as admin with your new password.';location.replace('/');}
 catch(error){byId('setupStatus').textContent=error.message;byId('setupSubmit').disabled=false;}
});
