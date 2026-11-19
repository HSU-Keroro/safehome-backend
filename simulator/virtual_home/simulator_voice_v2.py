"""Voice wording override; existing bridge and simulator sources stay intact."""
import json
from pathlib import Path
import simulator_bridge as bridge
H=Path(__file__).resolve().parent

def spoken_status(state,target):
    name=bridge.base.NAMES[target]
    particle='는' if name=='TV' else ('은' if (ord(name[-1])-0xAC00)%28 else '는')
    descriptions={'on':'켜져 있어요.','off':'꺼져 있어요.','open':'열려 있어요.',
                  'cleaning':'청소 중이에요.','paused':'일시 정지 상태예요.','stopped':'현재 위치에 정지한 상태예요.','returning':'충전대로 복귀 중이에요.','docked':'충전대에서 대기 중이에요.','closed':'닫혀 있어요.','locked':'잠겨 있어요.','unlocked':'잠금 해제 상태예요.'}
    result=f"{name}{particle} {descriptions[state['devices'][target]]}"
    if target=='door':result+=' 문은 '+descriptions[state['door_open']]
    if target=='gas':result+=' 가스불은 '+descriptions[state['gas_flame']]
    return result

class Handler(bridge.Handler):
    def send(self,data,status=200,**kwargs):
        if isinstance(data,dict) and 'spoken' in data:
            data=dict(data)
            event=next((e for e in reversed(data['state']['events']) if 'output' in e),{})
            out=event.get('output',{})
            if out.get('intent')=='device_status':data['spoken']=spoken_status(data['state'],out['targets'][0])
            else:data['spoken']=data['spoken'].replace('가상 ','').replace('가상','')
        return super().send(data,status,**kwargs)

def main():
    # Preserve the active scene/history during the wording-only restart.
    p=H/'state-before-voice-v2.json'
    if p.exists():
        state=json.loads(p.read_text());sim=bridge.base.SIM
        sim.devices=state['devices'];sim.flame=state['gas_flame'];sim.door_open=state['door_open']
        sim.pending=state['pending'];sim.draft=state['draft'];sim.results=state['results'];sim.events=state['events']
    bridge.Handler=Handler
    bridge.main()
if __name__=='__main__':main()
