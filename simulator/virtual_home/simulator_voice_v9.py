"""Explicit all-device overview endpoint. No model inference or device mutation."""
import json,time
from pathlib import Path
import simulator_bridge as bridge
from simulator_voice_v6 import Handler as RoutineHandler,RoutineSimulation
from device9_policy import describe_overview as describe
from status_overview_v3 import is_overview
from status_summary import routine_context,routine_overview
H=Path(__file__).resolve().parent
OVERVIEW_CACHE={}
class Handler(RoutineHandler):
    def handle_post(self):
        if self.path!='/api/board/overview':return super().handle_post()
        if self.headers.get('X-Sim-Token')!=bridge.base.TOKEN:self.send({'error':'인증 실패'},403);return
        try:
            n=int(self.headers.get('Content-Length','0'))
            if not 0<n<10000:raise ValueError('입력 크기')
            d=json.loads(self.rfile.read(n))
            if not isinstance(d,dict):raise ValueError('요청 객체')
            ident=d.get('request_id')
            if not isinstance(ident,str) or not 1<=len(ident)<=100:raise ValueError('request_id')
            if ident in OVERVIEW_CACHE:self.send(OVERVIEW_CACHE[ident]);return
            if d.get('revision')!=bridge.revision():self.send({'error':'상태가 바뀌었습니다. 다시 조회해 주세요.'},409);return
            if not is_overview(d.get('text')):raise ValueError('명시적인 전체 기기 상태 조회가 아닙니다.')
            sim=bridge.base.SIM
            # A new query supersedes prior proposals, but never changes device states or saved routine results.
            sim.pending=None;sim.draft=None;sim.spoken_override=None
            spoken=routine_overview(sim.snapshot()) if routine_context(d['text']) else describe(sim.snapshot())
            sim.record({'time':time.strftime('%H:%M:%S'),'input':d['text'],'source':'backend-overview','simulation_message':spoken,'backend_operation':'device_status_overview','model_inference':False})
            result={'request_id':ident,'spoken':spoken,'message':spoken,'state':sim.snapshot(),'backend_operation':'device_status_overview','model_inference':False,'routine_handled':True}
            OVERVIEW_CACHE[ident]=result
            if len(OVERVIEW_CACHE)>100:del OVERVIEW_CACHE[next(iter(OVERVIEW_CACHE))]
            self.send(result)
        except (ValueError,KeyError,TypeError) as e:self.send({'error':str(e)},400)
    def send(self,data,status=200,**kwargs):
        if isinstance(data,dict) and data.get('backend_operation')=='device_status_overview':
            # Bypass older single-target speech formatters and routine mutation hooks.
            return bridge.base.Handler.send(self,data,status,**kwargs)
        if isinstance(data,bytes) and kwargs.get('mime','').startswith('text/html'):
            poll="""<script>let overviewLast='';setInterval(async()=>{try{const r=await fetch('/api/state');const s=await r.json();const ev=s.events?.at(-1);if(ev?.source==='backend-overview'&&JSON.stringify(ev)!==overviewLast){overviewLast=JSON.stringify(ev);render(s);lastOutput=null;message=ev.simulation_message;$('message').textContent=message;$('output').textContent='전체 상태 조회 · 모델 추론 없음';$('source').textContent='기기 상태 조회';$('speakmodel').disabled=true;}}catch(e){}},1000);</script>"""
            data=data.replace(b'</html>',poll.encode()+b'</html>')
        return super().send(data,status,**kwargs)

def main():
    state=json.loads((H/'state-before-voice-v9.json').read_text());sim=RoutineSimulation()
    sim.devices=state['devices'];sim.flame=state['gas_flame'];sim.door_open=state['door_open']
    sim.pending=None;sim.draft=None;sim.results=state['results'];sim.events=state['events'];bridge.base.SIM=sim
    bridge.base.TOKEN=(H/'bridge-token').read_text().strip()
    from http.server import ThreadingHTTPServer
    server=ThreadingHTTPServer(('127.0.0.1',8766),Handler)
    print('http://127.0.0.1:8766 — 전체 상태 조회 + 취침/외출 묶음 정리',flush=True)
    try:server.serve_forever()
    finally:server.server_close()
if __name__=='__main__':main()
