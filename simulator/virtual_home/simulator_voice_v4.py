"""Hands-free application to virtual devices only. Original simulator remains unchanged."""
import json
from pathlib import Path
import simulator_bridge as bridge
from simulator_voice_v2 import Handler as PreviousHandler
H=Path(__file__).resolve().parent
DONE={('light','turn_on'):'불을 켰어요.',('light','turn_off'):'불을 껐어요.',
 ('heater','turn_on'):'전열기구를 켰어요.',('heater','turn_off'):'전열기구를 껐어요.',
 ('gas','open'):'가스 밸브를 열었어요.',('gas','close'):'가스 밸브를 닫았어요.',
 ('door','unlock'):'도어락 잠금을 해제했어요.',('door','lock'):'도어락을 잠갔어요.'}
DONE.update({('air_conditioner','turn_on'):'에어컨을 켰어요.',('air_conditioner','turn_off'):'에어컨을 껐어요.',
 ('tv','turn_on'):'티비를 켰어요.',('tv','turn_off'):'티비를 껐어요.',
 ('air_purifier','turn_on'):'공기청정기를 켰어요.',('air_purifier','turn_off'):'공기청정기를 껐어요.',
 ('curtain','open'):'커튼을 열었어요.',('curtain','close'):'커튼을 닫았어요.',
 ('robot_vacuum','start'):'로봇청소기로 청소를 시작했어요.',('robot_vacuum','pause'):'로봇청소기를 잠깐 멈췄어요.',
 ('robot_vacuum','stop'):'로봇청소기를 현재 위치에서 멈췄어요.',('robot_vacuum','turn_off'):'로봇청소기 전원을 껐어요.',
 ('robot_vacuum','return_to_base'):'로봇청소기를 충전대로 보냈어요.'})
class Handler(PreviousHandler):
    def send(self,data,status=200,**kwargs):
        if status==200 and isinstance(data,dict) and 'request_id' in data and 'spoken' in data:
            draft=data['state'].get('draft')
            if draft:
                # Only a validated, fresh request reaches SIM.accept and creates this draft.
                # Update the cached object itself so retries cannot apply a second time.
                event=next((e for e in reversed(data['state']['events']) if 'output' in e),{})
                output=event.get('output');text=event.get('input')
                message=bridge.base.SIM.apply(draft['id'])
                if draft['kind']=='control':spoken=DONE[draft['target'],draft['action']]
                else:
                    labels=bridge.base.LABELS;sim=bridge.base.SIM
                    spoken='기기 상태를 점검했어요. '+', '.join(bridge.base.NAMES[k]+' '+labels[sim.devices[k]] for k in ['gas','heater','light','door'])+' 상태예요.'
                bridge.base.SIM.events[-1].update(source='orangepi',output=output,input=text)
                bridge.base.SIM.events[-1].update({k:event[k] for k in ('raw_model_output','backend_interpretation','backend_guard') if k in event})
                data.update(message=message,spoken=spoken,state=bridge.base.SIM.snapshot())
        return super().send(data,status,**kwargs)
def main():
    state=json.loads((H/'state-before-voice-v4.json').read_text());sim=bridge.base.SIM
    sim.devices=state['devices'];sim.flame=state['gas_flame'];sim.door_open=state['door_open']
    sim.pending=state['pending'];sim.draft=None;sim.results=state['results'];sim.events=state['events']
    # Do not auto-apply a historical manual draft during this mode switch.
    from http.server import ThreadingHTTPServer
    bridge.base.TOKEN=(H/'bridge-token').read_text().strip()
    server=ThreadingHTTPServer(('127.0.0.1',8766),Handler)
    print('http://127.0.0.1:8766 — 직접 요청 자동 적용 / 제안은 음성 승인',flush=True)
    try:server.serve_forever()
    finally:server.server_close()
if __name__=='__main__':main()
