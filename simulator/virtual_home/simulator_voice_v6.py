"""Routine query -> one bundled cleanup proposal -> explicit voice consent."""
import copy,json,time,uuid
from pathlib import Path
import simulator_bridge as bridge
from simulator_voice_v5 import Handler as PreviousHandler
from routine_cleanup import plan,apply,describe,reply
from status_summary import routine_overview
from status_overview_v3 import is_overview
H=Path(__file__).resolve().parent

class RoutineSimulation(bridge.base.Simulation):
    def accept(self,output,text):
        self.spoken_override=None
        self.expire();previous=self.pending
        bridge.base.validate_output(output)
        if output['intent']=='device_control' and output['targets']==['door'] and output['action']=='lock' and self.door_open=='open':
            self.pending=None;self.draft=None
            message='현관문이 열려 있어 잠글 수 없어요. 먼저 문을 닫아 주세요.'
            self.spoken_override=message
            self.record({'time':time.strftime('%H:%M:%S'),'input':text,'output':output,'simulation_message':message,'source':'orangepi','backend_guard':'door_open'})
            return message
        if previous and previous['proposal']['kind']=='routine_cleanup' and output['intent'] in {'confirm',None}:
            r=reply(text,previous['proposal'])
            self.draft=None
            if r=='approve':
                self.pending=None;self.draft=dict(copy.deepcopy(previous['proposal']),id=uuid.uuid4().hex,expires_at=time.time()+60)
                message='묶음 정리 승인을 받았습니다.'
            elif r=='cancel':self.pending=None;message='정리하지 않고 그대로 둘게요.';self.spoken_override=message
            else:
                message='정리하려면 네, 취소하려면 아니라고 말씀해 주세요.';self.spoken_override=message
            self.record({'time':time.strftime('%H:%M:%S'),'input':text,'output':output,'simulation_message':message,'source':'orangepi'})
            return message
        if output['intent'] in {'sleep','leave_home'}:
            self.pending=None;self.draft=None
            p=plan(self.snapshot(),output['intent'])
            self.results.append({'routine':output['intent'],'devices':dict(self.devices),'time':time.strftime('%H:%M:%S'),'phase':'inspection'})
            # Explicit observation-only requests never acquire control permission.
            only=is_overview(text) or any(w in text.replace(' ','') for w in ['상태만','조회만','점검만','정리하지','변경하지','끄지말','그대로두'])
            if p['actions'] and not only:
                self.pending={'question':p['question'],'proposal':p,'expires_at':time.time()+60}
                message=p['question']
            else:message=routine_overview(self.snapshot()) if only else p['question']
            self.spoken_override=message
            self.record({'time':time.strftime('%H:%M:%S'),'input':text,'output':output,'simulation_message':message,'source':'orangepi'})
            return message
        message=super().accept(output,text)
        if output['intent']=='routine_result':
            matching=[r for r in self.results if output['action'] is None or r['routine']==output['action']]
            if matching:
                last=matching[-1];message='마지막 점검 당시 '+describe({'devices':last['devices']})
                self.spoken_override=message
        return message
    def apply(self,draft_id):
        d=self.draft
        if d and d['kind']=='routine_cleanup':
            if d['id']!=draft_id or d['expires_at']<=time.time():self.draft=None;raise ValueError('정리 승인이 만료됐습니다.')
            try:result,message=apply(self.snapshot(),d)
            except ValueError:self.draft=None;raise
            self.devices.update(result['devices']);
            if any(a['target']=='robot_vacuum' for a in d['actions']):self.robot_return_at=None
            self.flame=result['gas_flame'];self.door_open=result['door_open'];self.draft=None
            self.results.append({'routine':d['routine'],'devices':dict(result['devices']),'time':time.strftime('%H:%M:%S'),'phase':'cleanup','actions':d['actions']})
            self.record({'time':time.strftime('%H:%M:%S'),'simulation_message':message,'source':'orangepi'})
            return message
        if d and d['kind']=='control' and d['target']=='door':
            if d['action']=='lock' and self.door_open=='open':
                self.draft=None
                raise ValueError('현관문이 열려 있어 잠글 수 없어요. 먼저 문을 닫아 주세요.')
            physical=self.door_open
            message=super().apply(draft_id)
            self.door_open=physical
            return message
        if d and d['kind']=='control' and d['target']=='gas':
            observed_flame=self.flame;action=d['action']
            message=super().apply(draft_id)
            if action=='open':self.flame=observed_flame
            return message
        return super().apply(draft_id)

class Handler(PreviousHandler):
    def do_GET(self):
        if self.path=='/api/board/context':
            if self.headers.get('X-Sim-Token')!=bridge.base.TOKEN:self.send({'error':'인증 실패'},403);return
            with bridge.base.MUTATION_LOCK:
                ctx=bridge.base.SIM.context();p=bridge.base.SIM.pending
                self.send({'context':ctx,'revision':bridge.revision(),'backend_confirmation':bool(p and p['proposal']['kind'] in {'routine_cleanup','guarded_control'}),'dialogue_scope':__import__('dialogue_policy').scope(p['proposal']) if p else None})
        else:super().do_GET()
    def send(self,data,status=200,**kwargs):
        if status==200 and isinstance(data,dict) and 'request_id' in data and 'spoken' in data and not data.get('routine_handled'):
            sim=bridge.base.SIM;draft=data['state'].get('draft')
            if draft and draft['kind']=='routine_cleanup':
                event=next((e for e in reversed(data['state']['events']) if 'output' in e),{})
                message=sim.apply(draft['id']);sim.events[-1].update(output=event.get('output'),input=event.get('input'))
                data.update(message=message,spoken=message,state=sim.snapshot())
            elif getattr(sim,'spoken_override',None):
                data.update(message=sim.spoken_override,spoken=sim.spoken_override,state=sim.snapshot())
            data['routine_handled']=True
        if status==200 and isinstance(data,dict) and 'state' in data and data['state'].get('events'):
            gate=data['state']['events'][-1].get('backend_guard')
            if gate:data['execution_guard']=gate
        return super().send(data,status,**kwargs)

def main():
    state=json.loads((H/'state-before-voice-v6.json').read_text());sim=RoutineSimulation()
    sim.devices=state['devices'];sim.flame=state['gas_flame'];sim.door_open=state['door_open']
    sim.pending=None;sim.draft=None;sim.results=state['results'];sim.events=state['events'];bridge.base.SIM=sim
    bridge.base.TOKEN=(H/'bridge-token').read_text().strip()
    from http.server import ThreadingHTTPServer
    server=ThreadingHTTPServer(('127.0.0.1',8766),Handler)
    print('http://127.0.0.1:8766 — 취침/외출 점검 후 묶음 정리 음성 제안',flush=True)
    try:server.serve_forever()
    finally:server.server_close()
if __name__=='__main__':main()
