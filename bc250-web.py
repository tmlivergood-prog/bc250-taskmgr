#!/usr/bin/env python3
import json, os, glob, subprocess, threading, psutil
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlparse, parse_qs

PORT = 8765
HTML = """<!DOCTYPE html><html><head><meta charset="utf-8"><title>BC-250 Monitor</title>
<style>body{background:#0f1218;color:#e6edf3;font-family:sans-serif;margin:0;padding:12px;font-size:13px}
.top{display:flex;justify-content:space-between;align-items:center;border-bottom:1px solid #262c3a;padding-bottom:8px;margin-bottom:10px}
h2{margin:0;color:#00d4ff;font-size:15px}.btn{border:none;padding:5px 9px;border-radius:4px;cursor:pointer;color:#fff;font-weight:bold}
.red{background:#e11d48}.org{background:#d97706}.blu{background:#2563eb}
.grid{display:grid;grid-template-columns:repeat(4,1fr);gap:6px;margin-bottom:10px}
.card{background:#181d27;padding:8px;border-radius:5px}.val{font-size:15px;font-weight:bold;color:#00d4ff}
input{background:#181d27;border:1px solid #2e3646;color:#fff;padding:5px;border-radius:4px;width:220px;margin-bottom:8px}
table{width:100%;border-collapse:collapse;background:#181d27}th,td{padding:5px 7px;border-bottom:1px solid #242a38;text-align:left}
th{color:#00d4ff;background:#1f2533}</style></head><body>
<div class="top"><h2>BC-250 Web Monitor</h2><button class="btn red" onclick="stopSrv()">X Close Server</button></div>
<div class="grid"><div class="card">CPU<div class="val" id="c">--</div></div><div class="card">RAM<div class="val" id="r">--</div></div>
<div class="card">GPU<div class="val" id="g">--</div></div><div class="card">Temp<div class="val" id="t">--</div></div></div>
<button class="btn blu" onclick="m='p';ren()">Processes</button> <button class="btn blu" onclick="m='s';ren()">Services</button>
<input id="q" placeholder="Filter..." oninput="ren()">
<table><thead id="th"></thead><tbody id="tb"></tbody></table>
<script>let m='p',d={procs:[],svcs:[]};
async function poll(){try{d=await(await fetch('/api/s')).json();c.textContent=d.cpu+'%';r.textContent=d.ram;g.textContent=d.gpu;t.textContent=d.temp;ren()}catch(e){}}
function ren(){const f=q.value.toLowerCase();
if(m==='p'){th.innerHTML='<tr><th>PID</th><th>Name</th><th>CPU</th><th>RAM</th><th>Action</th></tr>';
tb.innerHTML=d.procs.filter(p=>!f||p.n.toLowerCase().includes(f)||String(p.p).includes(f)).map(p=>`<tr><td>${p.p}</td><td>${p.n}</td><td>${p.c}%</td><td>${p.r}M</td><td><button class="btn org" onclick="kp(${p.p},15)">End</button> <button class="btn red" onclick="kp(${p.p},9)">Kill</button></td></tr>`).join('')}
else{th.innerHTML='<tr><th>Scope</th><th>Unit</th><th>State</th><th>Action</th></tr>';
tb.innerHTML=d.svcs.filter(s=>!f||s.u.toLowerCase().includes(f)).map(s=>`<tr><td>${s.sc}</td><td>${s.u}</td><td>${s.st}</td><td><button class="btn blu" onclick="sa('${s.sc}','${s.u}','restart')">Restart</button> <button class="btn red" onclick="sa('${s.sc}','${s.u}','stop')">Stop</button></td></tr>`).join('')}}
async function kp(p,s){await fetch(`/api/k?p=${p}&s=${s}`,{method:'POST'});poll()}
async function sa(sc,u,a){await fetch(`/api/sv?sc=${sc}&u=${encodeURIComponent(u)}&a=${a}`,{method:'POST'});setTimeout(poll,500)}
async function stopSrv(){await fetch('/api/x',{method:'POST'});document.body.innerHTML='<h2 style="color:#00d4ff;padding:20px">Server closed.</h2>'}
setInterval(poll,2000);poll();</script></body></html>"""
def stats():
    tmp, gpu = "N/A", "N/A"
    for p in glob.glob("/sys/class/hwmon/hwmon*/temp*_input"):
        try:
            nf = os.path.join(os.path.dirname(p), "name")
            if (open(nf).read().strip() if os.path.exists(nf) else "") in ("k10temp","amdgpu","zenpower"):
                v = int(open(p).read().strip())/1000.0
                if 10 < v < 125: tmp = f"{v:.1f}C"; break
        except Exception: pass
    for p in glob.glob("/sys/class/drm/card*/device/gpu_busy_percent"):
        try: gpu = open(p).read().strip()+"%"; break
        except Exception: pass
    mem = psutil.virtual_memory(); procs = []
    for p in psutil.process_iter(["pid","name","cpu_percent","memory_info"]):
        try:
            i = p.info; rm = round(i["memory_info"].rss/1048576,1) if i["memory_info"] else 0
            procs.append({"p":i["pid"],"n":i["name"],"c":round(i["cpu_percent"] or 0,1),"r":rm})
        except Exception: pass
    procs.sort(key=lambda x:(x["c"],x["r"]),reverse=True); svcs = []
    for sc, fl in (("user",["--user"]),("system",[])):
        r = subprocess.run(["systemctl",*fl,"list-units","--type=service","--state=running","--no-pager","--no-legend","--plain"],capture_output=True,text=True)
        for l in r.stdout.splitlines():
            pt = l.split(None,4)
            if len(pt)>=4: svcs.append({"sc":sc,"u":pt[0],"st":f"{pt[2]} ({pt[3]})"})
    return {"cpu":psutil.cpu_percent(),"ram":f"{mem.used//1048576}/{mem.total//1048576}M","gpu":gpu,"temp":tmp,"procs":procs[:80],"svcs":svcs}

class H(BaseHTTPRequestHandler):
    def log_message(self,*a): pass
    def do_GET(self):
        self.send_response(200)
        if self.path=="/api/s": self.send_header("Content-Type","application/json"); self.end_headers(); self.wfile.write(json.dumps(stats()).encode())
        else: self.send_header("Content-Type","text/html"); self.end_headers(); self.wfile.write(HTML.encode())
    def do_POST(self):
        u = urlparse(self.path); q = parse_qs(u.query)
        if u.path=="/api/k": os.kill(int(q["p"][0]),int(q["s"][0]))
        elif u.path=="/api/sv":
            sc,un,ac = q["sc"][0],q["u"][0],q["a"][0]
            subprocess.Popen(["systemctl","--user",ac,un] if sc=="user" else ["pkexec","systemctl",ac,un])
        elif u.path=="/api/x": threading.Thread(target=self.server.shutdown,daemon=True).start()
        self.send_response(200); self.end_headers()

if __name__=="__main__": ThreadingHTTPServer(("127.0.0.1",PORT),H).serve_forever()
