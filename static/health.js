'use strict';
window.addEventListener('error',event=>{
 const notice=document.getElementById('notice');if(!notice)return;
 if(event.target instanceof HTMLScriptElement)notice.textContent='A dashboard script did not load. Hard refresh with Ctrl+Shift+R. If it persists, check that the updated Docker image is running.';
 else if(event.message)notice.textContent='Dashboard interface error: '+event.message+'. Hard refresh with Ctrl+Shift+R; check container logs if it persists.';
},true);
window.addEventListener('unhandledrejection',()=>{
 const notice=document.getElementById('notice');if(notice)notice.textContent='A dashboard operation failed. Reload the page and retry. Check the connection settings if data is unavailable.';
});
