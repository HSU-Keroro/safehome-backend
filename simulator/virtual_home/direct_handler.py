"""Direct text endpoint reuses authentication, revision, validation and all existing execution guards."""
import io,json
from backend_bridge import handle_get, handle_post
import simulator_bridge as bridge
from simulator_voice_v9 import Handler as PreviousHandler
from guarded_simulation import GuardedSimulation
from direct_commands import parse_direct
class DirectSimulation(GuardedSimulation):
 direct_operation=False
 def record(self,event):
  if self.direct_operation:event.update(backend_operation='direct_device_request',model_inference=False)
  return super().record(event)
class Handler(PreviousHandler):
 def do_GET(self):
  if handle_get(self,bridge):return
  return super().do_GET()
 def handle_post(self):
  if handle_post(self,bridge):return
  self.backend_direct=False
  if self.path!='/api/board/direct':return super().handle_post()
  if self.headers.get('X-Sim-Token')!=bridge.base.TOKEN:self.send({'error':'인증 실패'},403);return
  try:
   n=int(self.headers.get('Content-Length','0'))
   if not 0<n<10000:raise ValueError('입력 크기')
   data=json.loads(self.rfile.read(n))
   if not isinstance(data,dict) or set(data)!={'text','request_id','revision'}:raise ValueError('요청 필드')
   out=parse_direct(data['text'])
   if out is None:raise ValueError('명확한 단일 기기 요청이 아닙니다.')
   data['output']=out;body=json.dumps(data,ensure_ascii=False).encode()
   self.path='/api/board/result';self.rfile=io.BytesIO(body)
   if hasattr(self.headers,'replace_header'):self.headers.replace_header('Content-Length',str(len(body)))
   else:self.headers['Content-Length']=str(len(body))
   self.backend_direct=True;bridge.base.SIM.direct_operation=True
   try:return super().handle_post()
   finally:bridge.base.SIM.direct_operation=False
  except (ValueError,KeyError,TypeError) as e:self.send({'error':str(e)},400)
 def send(self,data,status=200,**kwargs):
  if isinstance(data,dict) and getattr(self,'backend_direct',False) and 'request_id' in data:
   data.update(backend_operation='direct_device_request',model_inference=False)
  if isinstance(data,bytes) and kwargs.get('mime','').startswith('text/html'):
   data=data.replace(b"$('source').textContent='Orange Pi "+'양자화 모델'.encode()+b"';",b"$('source').textContent=ev.backend_operation==='direct_device_request'?'"+'명확한 요청 · 백엔드 처리'.encode()+b"':'Orange Pi "+'양자화 모델'.encode()+b"';")
  return super().send(data,status,**kwargs)
