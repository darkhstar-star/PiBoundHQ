'use strict';
document.getElementById('loginForm').addEventListener('submit',async e=>{
 e.preventDefault();const get=id=>document.getElementById(id);get('loginSubmit').disabled=true;
 try{const r=await fetch('/api/login',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({username:get('loginUser').value,password:get('loginPassword').value,otp:get('loginOTP').value.trim()})});const d=await r.json();if(!r.ok)throw Error(d.error);location.replace('/');}catch(e){get('loginStatus').textContent=e.message;get('loginSubmit').disabled=false;}
});
