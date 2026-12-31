#!/usr/bin/env python3
"""SignBridge Counter - IRIS 5. Key only from env SIGNSPEAK_API_KEY.
Live: POST /files (purpose before file) -> poll ready -> POST /sign/translations
{model:iris.5.glance,input:{file_id}} -> poll GET. Generations {input:{text}}.
Speech POST /audio/speech {input:text}. Base https://api.sign-speak.com/v1
"""
import json,os,time,urllib.request,urllib.error,uuid
from http.server import BaseHTTPRequestHandler,ThreadingHTTPServer
from pathlib import Path
HERE=Path(__file__).parent
KEY=os.environ.get("SIGNSPEAK_API_KEY","")
BASE=os.environ.get("SIGNSPEAK_API_BASE","https://api.sign-speak.com/v1").rstrip("/")
MOCK=not KEY
def req(method,path,data=None,ctype="application/json"):
    r=urllib.request.Request(BASE+path,data=data,method=method,headers={"Authorization":f"Bearer {KEY}","Content-Type":ctype})
    try:
        with urllib.request.urlopen(r,timeout=180) as resp:
            b=resp.read(); return resp.status,(json.loads(b) if b and b[:1] in b"{[" else b)
    except urllib.error.HTTPError as e:
        b=e.read()
        try: return e.code,json.loads(b)
        except: return e.code,{"error":b.decode(errors="ignore")[:500]}
def poll(path,timeout=600):
    end=time.time()+timeout
    while time.time()<end:
        s,d=req("GET",path)
        if isinstance(d,dict) and d.get("status") in ("completed","failed","canceled","ready","rejected"): return s,d
        time.sleep(3)
    return 504,{"error":"poll timeout"}
def upload(filename,ctype,data,purpose="sign_translation"):
    boundary="----sb"+uuid.uuid4().hex
    body=b""
    body+=f"--{boundary}\r\nContent-Disposition: form-data; name=\"purpose\"\r\n\r\n{purpose}\r\n".encode()
    body+=f"--{boundary}\r\nContent-Disposition: form-data; name=\"file\"; filename=\"{filename}\"\r\nContent-Type: {ctype}\r\n\r\n".encode()+data+f"\r\n--{boundary}--\r\n".encode()
    s,d=req("POST","/files",body,f"multipart/form-data; boundary={boundary}")
    if s>=300: return s,d
    fid=d.get("id") or d.get("file_id")
    if d.get("status")!="ready":
        s,d=poll(f"/files/{fid}",180)
    return s,{**d,"id":fid}
class H(BaseHTTPRequestHandler):
    def sendb(self,code,body,ctype="application/json"):
        if isinstance(body,(dict,list)): body=json.dumps(body).encode()
        self.send_response(code);self.send_header("Content-Type",ctype);self.send_header("Content-Length",str(len(body)));self.end_headers();self.wfile.write(body)
    def do_GET(self):
        if self.path in ("/","/index.html"): self.sendb(200,(HERE/"index.html").read_bytes(),"text/html; charset=utf-8")
        elif self.path=="/health": self.sendb(200,{"ok":True,"mock":MOCK,"model":"iris.5.glance"})
        elif self.path=="/api/models":
            s,d=req("GET","/models?modality=slg"); self.sendb(s,d)
        else: self.sendb(404,{"error":"not found"})
    def do_POST(self):
        n=int(self.headers.get("Content-Length") or 0); raw=self.rfile.read(n)
        try:
            if self.path=="/api/sign-to-text":
                if MOCK: return self.sendb(200,{"mock":True,"text":"Hello, I need to pick up my prescription.","segments":[{"start":0,"end":3.2,"text":"Hello, I need to pick up my prescription."}]})
                fn=self.headers.get("X-Filename","clip.mp4"); ct=self.headers.get("Content-Type","video/mp4")
                s,f=upload(fn,ct,raw)
                if s>=300 or f.get("status")=="rejected": return self.sendb(502,{"error":"upload failed","detail":f})
                s,d=req("POST","/sign/translations",json.dumps({"model":"iris.5.glance","input":{"file_id":f["id"]}}).encode())
                if s>=300: return self.sendb(s,d)
                s,d=poll(f"/sign/translations/{d['id']}")
                return self.sendb(200 if d.get("status")=="completed" else 502,d)
            payload=json.loads(raw or b"{}")
            if self.path=="/api/text-to-sign":
                if MOCK: return self.sendb(200,{"mock":True,"text":payload.get("text",""),"note":"mock avatar"})
                s,d=req("POST","/sign/generations",json.dumps({"model":os.environ.get("SIGNSPEAK_GEN_MODEL","iris.5.glance"),"input":{"text":payload.get("text","")}}).encode())
                if s>=300: return self.sendb(s,d)
                s,d=poll(f"/sign/generations/{d['id']}")
                out=d.get("output") or {}
                return self.sendb(200,{"text":payload.get("text",""),"video_url":out.get("url"),"status":d.get("status"),"detail":d})
            if self.path=="/api/speech":
                if MOCK: return self.sendb(200,{"mock":True})
                s,d=req("POST","/audio/speech",json.dumps({"input":payload.get("text","")}).encode())
                if isinstance(d,bytes): return self.sendb(200,d,"audio/mpeg")
                return self.sendb(s,d)
            self.sendb(404,{"error":"not found"})
        except Exception as e: self.sendb(502,{"error":str(e)})
    def log_message(self,*a): pass
if __name__=="__main__":
    port=int(os.environ.get("PORT","8765")); print(f"SignBridge {port} mock={MOCK}")
    ThreadingHTTPServer(("0.0.0.0",port),H).serve_forever()
