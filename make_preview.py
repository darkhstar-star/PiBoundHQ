from pathlib import Path
import re
root=Path(__file__).parent
html=(root/'static/index.html').read_text()
css=(root/'static/style.css').read_text()
html=re.sub(r'<link rel="stylesheet" href="[^"]+">',lambda _: '<style>'+css+'</style>',html)
def scripts(m):
    name=m.group(1)
    js=(root/'static'/name).read_text()
    if name=='app.js':
        js=js.replace(' demo=false,',' demo=true,') if ' demo=false,' in js else js.replace('demo=false,busy','demo=true,busy')
        # Standalone form and initialization without any server requests.
        start=js.index("$('configForm').addEventListener('submit'")
        js=js[:start]+"""$('configForm').addEventListener('submit',e=>{e.preventDefault();$('saveStatus').textContent='Standalone demo. Install PiBoundHQ to connect Pi-holes.';});
(async()=>{initPreferences();$('demo').checked=true;$('demo').disabled=true;initExplorer();initMonitor();initSMTP();initInfrastructure();initMaintenance();renderSettings();render();fillResourceSelect();const route=location.hash.slice(1);if(titles[route])navigate(route);setInterval(()=>{if(live&&!document.hidden)refresh();},2000);})();
"""
    return '<script>'+js.replace('</script','<\\/script')+'</script>'
# move inline scripts to end so DOM exists before app script runs
tags=re.findall(r'<script defer src="/([^?"]+)\?v=\d+"></script>',html)
html=re.sub(r'<script defer src="/[^"]+"></script>','',html)
class M:
    def __init__(self,n):self.n=n
    def group(self,i):return self.n
html=html.replace('</body>',''.join(scripts(M(n)) for n in tags)+'</body>')
(root/'preview.html').write_text(html)
