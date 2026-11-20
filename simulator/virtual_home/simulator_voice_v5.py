"""Explicit user-approved short assent guard, scoped to live simulator questions."""
import io,json,re
from pathlib import Path
import simulator_bridge as bridge
from simulator_voice_v4 import Handler as AutoHandler
H=Path(__file__).resolve().parent
KNOWN=set(json.loads((H/'policy.json').read_text())['standard_questions'].values())
KNOWN.update(['취침 전 안전 점검을 해 드릴까요?','외출 전 안전 점검을 해 드릴까요?'])

def is_assent(text,context):
    return (isinstance(text,str) and re.fullmatch(r'\s*어[.!。！]?\s*',text) is not None
            and context.get('pending_confirmation') is True
            and context.get('last_system_message') in KNOWN)

class Handler(AutoHandler):
    def handle_post(self):
        self.assent_guard=None
        if self.path=='/api/board/result' and self.headers.get('X-Sim-Token')==bridge.base.TOKEN:
            try:n=int(self.headers.get('Content-Length','0'))
            except ValueError:return super().handle_post()
            if not 0<n<20000:return super().handle_post()
            body=self.rfile.read(n)
            try:
                d=json.loads(body)
                # Check actual expiry/scene revision under the existing mutation lock.
                if d.get('revision')==bridge.revision() and is_assent(d.get('text'),bridge.base.SIM.context()):
                    bridge.base.validate_output(d['output'])
                    effective=dict(intent='confirm',needs_confirm=False,targets=[],action='approve',response='진행할게요.')
                    self.assent_guard={'rule':'live_question_short_uh_assent_v1','text':d['text'],'model_output':d['output'],'effective_output':effective}
                    d['output']=effective
                    body=json.dumps(d,ensure_ascii=False).encode()
            except (ValueError,KeyError,TypeError):
                pass
            # The original endpoint repeats authentication, revision, schema and pending checks.
            self.rfile=io.BytesIO(body);self.headers.replace_header('Content-Length',str(len(body))) if hasattr(self.headers,'replace_header') else self.headers.update({'Content-Length':str(len(body))})
        return super().handle_post()
    def send(self,data,status=200,**kwargs):
        guard=getattr(self,'assent_guard',None)
        if status==200 and guard and isinstance(data,dict) and 'request_id' in data:
            data['guard']=guard
            if bridge.base.SIM.events:bridge.base.SIM.events[-1]['guard']=guard
        return super().send(data,status,**kwargs)

def main():
    state=json.loads((H/'state-before-voice-v5.json').read_text());sim=bridge.base.SIM
    sim.devices=state['devices'];sim.flame=state['gas_flame'];sim.door_open=state['door_open']
    sim.pending=state['pending'];sim.draft=None;sim.results=state['results'];sim.events=state['events']
    bridge.base.TOKEN=(H/'bridge-token').read_text().strip()
    from http.server import ThreadingHTTPServer
    server=ThreadingHTTPServer(('127.0.0.1',8766),Handler)
    print('http://127.0.0.1:8766 — 자동 적용 / 유효한 질문 뒤 어=승인 보정',flush=True)
    try:server.serve_forever()
    finally:server.server_close()
if __name__=='__main__':main()
