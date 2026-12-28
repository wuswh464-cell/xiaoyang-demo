"""本机审核站。每个请求在独立临时目录处理。"""
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer as HTTPServer
import os,sys,tempfile,webbrowser,threading,traceback,json
import base64
from urllib.parse import unquote
from pathlib import Path
from engine import ROOT,analyze,patch,require,RULES
worker=threading.Lock()
class Handler(BaseHTTPRequestHandler):
 def setup(self):
  super().setup()
  self.connection.settimeout(60)
 def send_data(self,data,mime='application/json',code=200):
  if not isinstance(data,bytes):data=json.dumps(data,ensure_ascii=False).encode()
  self.send_response(code)
  self.send_header('Content-Type',mime)
  self.send_header('Content-Length',str(len(data)))
  self.send_header('Cache-Control','no-store')
  self.send_header('X-Content-Type-Options','nosniff')
  self.send_header('Content-Security-Policy',"default-src 'self'; base-uri 'none'; object-src 'none'; frame-ancestors 'none'; form-action 'none'; style-src 'self' 'unsafe-inline'; img-src 'self' data: blob:")
  self.end_headers();self.wfile.write(data)
 def local(self):
  return self.headers.get('Host')==self.server.addr and self.headers.get('Origin','http://'+self.server.addr)=='http://'+self.server.addr
 def do_GET(self):
  if not self.local():return self.send_error(403)
  if self.path=='/health':return self.send_data(dict(service='thesis-local',version='2.0-candidate',rules=len(RULES),busy=worker.locked()))
  if self.path=='/api/standards/bundled':
   meta=json.loads((ROOT/'bundled_standard.json').read_text(encoding='utf-8'))
   return self.send_data({**meta,'ruleCount':len(RULES)})
  if self.path=='/rules':return self.send_data([dict(id=x['id'],criterion=x['criterion'],scope=x['applies'],level=x['level'],source=x['source'],basis=x['excerpt']) for x in RULES])
  files={'/':('index.html','text/html; charset=utf-8'),'/app.js':('app.js','text/javascript; charset=utf-8'),'/style.css':('style.css','text/css; charset=utf-8')}
  if self.path not in files:return self.send_error(404)
  name,mime=files[self.path];self.send_data((ROOT/name).read_bytes(),mime)
 def do_POST(self):
  if not self.local() or self.headers.get('X-Local-Audit')!='1':return self.send_error(403)
  if self.path=='/api/standards/inspect':
   try:
    from standards import inspect, MAX_BYTES
    size=int(self.headers.get('Content-Length',0))
    if not 0<size<=MAX_BYTES:raise ValueError('标准文件必须小于 25 MB')
    name=unquote(self.headers.get('X-File-Name',''))
    if not name or '/' in name or '\\' in name or len(name)>240:raise ValueError('标准文件名无效')
    data=self.rfile.read(size)
    if len(data)!=size:raise ValueError('标准文件传输中断')
    return self.send_data(inspect(name,data))
   except (ValueError,KeyError) as exc:return self.send_data({'error':str(exc)},code=422)
   except Exception:
    traceback.print_exc(limit=2)
    return self.send_data({'error':'标准文件读取失败'},code=422)
  if self.path=='/api/audits/custom':
   try:
    encoded=self.headers.get('X-Rule-Package','')
    if not 0<len(encoded)<12000:raise ValueError('规则包过大或为空')
    package=json.loads(base64.b64decode(encoded,validate=True).decode('utf-8'))
    size=int(self.headers.get('Content-Length',0))
    if not 0<size<=150*1024*1024:raise ValueError('论文大小无效')
    with worker,tempfile.TemporaryDirectory() as folder:
     path=Path(folder)/'paper.docx'
     with path.open('xb') as output:
      remaining=size
      while remaining:
       chunk=self.rfile.read(min(remaining,1024*1024))
       if not chunk:raise ValueError('论文传输中断')
       output.write(chunk);remaining-=len(chunk)
     from custom_audit import audit
     return self.send_data(audit(path,package))
   except (ValueError,KeyError,UnicodeError) as exc:return self.send_data({'error':str(exc)},code=422)
   except Exception:
    traceback.print_exc(limit=2)
    return self.send_data({'error':'自定义审核失败'},code=422)
  if self.path=='/stop':
   if worker.locked():return self.send_data({'error':'仍在审核，请稍后关闭'},code=409)
   self.send_data({'stopping':True})
   threading.Thread(target=self.server.shutdown,daemon=True).start()
   return
  if self.path not in ('/audit','/repair','/render','/compare','/preview','/convert'):return self.send_error(404)
  try:
   size=int(self.headers.get('Content-Length',0));word=int(self.headers.get('X-Word-Size',0))
   require(0<word<=size<=(300 if self.path=='/compare' else 150)*1024**2,'两份文件合计需在 150 MB 以内')
   with worker,tempfile.TemporaryDirectory() as folder:
    def receive(name,n):
     f=Path(folder)/name
     with f.open('xb') as fp:
      while n:
       chunk=self.rfile.read(min(n,1024*1024));require(chunk,'传输中断');fp.write(chunk);n-=len(chunk)
     return f
    if self.path=='/convert':
     from word_export import legacy
     from engine import validate
     require(size==word and self.headers.get('X-Trusted-Doc')=='1','请先确认文件来源')
     doc=legacy(receive('paper.doc',word));validate(doc)
     return self.send_data(doc.read_bytes(),'application/vnd.openxmlformats-officedocument.wordprocessingml.document')
    file=receive('paper.docx',word);pdf=receive('view.pdf',size-word) if size>word else None
    if self.path in ('/compare','/preview'):
     from visual import difference,preview
     if self.path=='/preview':
      return self.send_data(preview(file,int(self.headers['X-Index']),json.loads(self.headers.get('X-Rect','null'))),'image/png')
     return self.send_data(difference(file,pdf,self.headers.get('X-Options','').split(',')))
    if self.path=='/render':
     require(pdf is None,'排版仅接收一份 DOCX')
     from engine import validate
     from word_export import export
     validate(file)
     return self.send_data(export(file).read_bytes(),'application/pdf')
    a=analyze(file,pdf)
    if self.path=='/audit':return self.send_data(a)
    require(self.headers.get('X-Original')==a['inputs']['.docx'] and self.headers.get('X-PDF','')==a['inputs'].get('.pdf',''),'文件已变化，请重新审核')
    chosen=set(self.headers.get('X-Options','').split(','))
    require(chosen and chosen<={x[0] for x in a['options']},'请重新核对修改选项')
    return self.send_data(patch(file,chosen,a),'application/vnd.openxmlformats-officedocument.wordprocessingml.document')
  except (ConnectionResetError,BrokenPipeError):pass
  except Exception as exc:
   traceback.print_exc(limit=2)
   msg=str(exc) if type(exc)==ValueError and any('\u4e00'<=ch<='\u9fff' for ch in str(exc)) else '读取失败，请确认 Word 可打开文档，并使用未加密的 DOCX 和 PDF。'
   try:self.send_data({'error':msg},code=422)
   except (BrokenPipeError,ConnectionResetError):pass
def serve(port=8788):
 if port==8786:raise SystemExit('8786 为正式站端口')
 addr='127.0.0.1:'+str(port)
 if '--open' in sys.argv or '--stop' in sys.argv:
  from http.client import HTTPConnection
  con=HTTPConnection('127.0.0.1',port,timeout=3)
  try:
   con.request('GET','/health')
   info=json.loads(con.getresponse().read())
   if info.get('service')!='thesis-local':raise SystemExit('端口已被其他应用占用')
   if '--stop' in sys.argv:
    con.request('POST','/stop',headers={'X-Local-Audit':'1'})
    reply=con.getresponse()
    if reply.status!=200:raise SystemExit('审核尚未结束，请稍后重试')
   else:webbrowser.open('http://'+addr+'/')
   return
  except ConnectionRefusedError:
   if '--stop' in sys.argv:return
  finally:con.close()
 if port==8786:raise SystemExit('候选站使用独立端口')
 server=HTTPServer(('127.0.0.1',port),Handler)
 server.addr='127.0.0.1:'+str(server.server_port)
 url='http://'+server.addr+'/'
 print('论文审核站',url,flush=True)
 if '--open' in sys.argv:threading.Timer(.5,lambda:webbrowser.open(url)).start()
 try:server.serve_forever()
 finally:server.server_close()
if __name__=='__main__':serve(int(os.environ.get('THESIS_PORT','8788')))
