"""Local virtual devices. No IoT/network device clients, no training, no model download."""
from http.server import ThreadingHTTPServer, BaseHTTPRequestHandler
from pathlib import Path
import argparse
import importlib.util
import json
import secrets
import sys
import time
import threading
import uuid

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path.insert(0, str(HERE))
from device9_policy import validate as validate_output, NAMES, ACTIONS, P
CONFIRMATION_QUESTIONS = {(d, a): P['standard_questions'][f'{d}/{a}']
                          for d, actions in P['allowed_control'].items() for a in actions}

LABELS = {'on':'켜짐','off':'꺼짐','open':'열림','closed':'닫힘','locked':'잠김','unlocked':'잠금 해제','cleaning':'청소 중','paused':'일시 정지','returning':'충전대 복귀 중','docked':'충전대 대기'}

class Simulation:
    def __init__(self):
        self.events=[]
        self.reset()
    def reset(self):
        self.devices={'light':'on','gas':'open','heater':'on','door':'unlocked',
                      'air_conditioner':'off','tv':'off','air_purifier':'off','curtain':'open','robot_vacuum':'docked'}
        self.robot_return_at=None
        self.flame='off'; self.door_open='closed'
        self.pending=None; self.draft=None; self.results=[]
    def snapshot(self):
        self.expire()
        return {'devices':self.devices,'gas_flame':self.flame,'door_open':self.door_open,
                'pending':self.pending,'draft':self.draft,'results':self.results,
                'events':self.events[-12:],'real_device_execution':False}
    def expire(self):
        if self.robot_return_at is not None and self.robot_return_at<=time.time():
            self.devices['robot_vacuum']='docked'; self.robot_return_at=None
        if self.pending and self.pending['expires_at']<=time.time():
            self.pending=None
    def context(self):
        self.expire()
        return {'last_system_message':self.pending['question'] if self.pending else None,
                'pending_confirmation':self.pending is not None}
    def record(self, event):
        self.events.append(event)
    def accept(self, output, text):
        ctx=self.context(); previous=self.pending
        self.draft=None
        validate_output(output)
        intent=output['intent']
        if intent=='confirm' and not previous:
            raise ValueError('유효한 확인 대기가 없습니다.')
        # Any new interpretation replaces the old proposal; no queued hidden actions.
        self.pending=None
        message='가상 상태를 변경하지 않았습니다.'
        if intent=='confirm':
            if output['action']=='cancel': message='이전 가상 제안을 취소했습니다.'
            else:
                self.draft=dict(previous['proposal'],id=uuid.uuid4().hex,expires_at=time.time()+60)
                message='이전 제안 승인으로 해석했습니다. 입력과 JSON을 확인한 뒤 직접 적용하세요.'
        elif intent in {'device_control','leave_home','sleep'}:
            proposal={'kind':'control','target':output['targets'][0],'action':output['action']} if intent=='device_control' else {'kind':'routine','routine':intent}
            if output['needs_confirm']:
                target=proposal.get('target');action=proposal.get('action')
                question=(CONFIRMATION_QUESTIONS[(target,action)] if target else ('외출' if intent=='leave_home' else '취침')+' 전 안전 점검을 해 드릴까요?')
                self.pending={'question':question,'proposal':proposal,'expires_at':time.time()+60}
                message=question
            else:
                self.draft=dict(proposal,id=uuid.uuid4().hex,expires_at=time.time()+60)
                message='해석을 확인한 뒤 가상 적용 버튼을 누르세요.'
        elif intent=='device_status':
            target=output['targets'][0]
            if target=='gas': message=f"가상 가스 밸브: {LABELS[self.devices['gas']]}, 가스불: {LABELS[self.flame]}. JSON만으로 세부 조회를 확정할 수 없어 둘 다 표시합니다."
            elif target=='door': message=f"가상 도어락: {LABELS[self.devices['door']]}, 문: {LABELS[self.door_open]}. JSON만으로 세부 조회를 확정할 수 없어 둘 다 표시합니다."
            else: message=f'가상 {NAMES[target]} 상태: {LABELS[self.devices[target]]}'
        elif intent=='routine_result':
            matching=[r for r in self.results if output['action'] is None or r['routine']==output['action']]
            message=json.dumps(matching[-1]['devices'],ensure_ascii=False) if matching else '저장된 가상 점검 결과가 없습니다.'
        self.record({'time':time.strftime('%H:%M:%S'),'input':text,'context':ctx,'output':output,'simulation_message':message})
        return message
    def set_scene(self, device, value):
        allowed={key:set(actions.values()) for key,actions in ACTIONS.items()}
        allowed['robot_vacuum'].add('docked')
        allowed['door_open']={'open','closed'}
        if device not in allowed or value not in allowed[device]:
            raise ValueError('허용되지 않은 가상 초기 상태')
        if device=='door_open' and value=='open' and self.devices['door']=='locked':
            raise ValueError('도어락이 잠겨 있습니다. 가상 잠금 해제 후 문을 여세요.')
        if device=='door' and value=='locked' and self.door_open=='open':
            raise ValueError('문이 열려 있습니다. 가상 문을 닫은 뒤 잠그세요.')
        if device=='door_open':self.door_open=value
        else:self.devices[device]=value
        if device=='robot_vacuum': self.robot_return_at=time.time()+4 if value=='returning' else None
        self.pending=None;self.draft=None
        message=f"가상환경 직접 설정: {'문' if device=='door_open' else NAMES[device]} {LABELS[value]} (AI 명령 아님)"
        self.record({'time':time.strftime('%H:%M:%S'),'source':'manual_scene_setup','simulation_message':message})
        return message

    def apply(self, draft_id):
        d=self.draft
        if not d or d['id']!=draft_id or d['expires_at']<=time.time():
            self.draft=None
            raise ValueError('적용할 해석이 없거나 60초가 지났습니다. 다시 해석하세요.')
        if d['kind']=='control':
            state=ACTIONS[d['target']][d['action']]
            if d['target']=='robot_vacuum': self.robot_return_at=time.time()+4 if state=='returning' else None
            self.devices[d['target']]=state
            if d['target']=='door':
                self.door_open='open' if d['action']=='unlock' else 'closed'
            if d['target']=='gas':
                self.flame='on' if d['action']=='open' else 'off'
            message=f"가상 {NAMES[d['target']]}: {LABELS[state]}"
        else:
            # Routine = observation only. Do not assume blanket permission to control all devices.
            self.results.append({'routine':d['routine'],'devices':{key:self.devices[key] for key in ('gas','heater','light','door')},'time':time.strftime('%H:%M:%S')})
            message='가상 기기 상태를 점검해 기록했습니다. 기기 상태는 변경하지 않았습니다.'
        self.draft=None
        self.record({'time':time.strftime('%H:%M:%S'),'simulation_message':message})
        return message

class Services:
    def predict(self, *args, **kwargs):
        raise ValueError('모델 요청은 공통 백엔드 /api/v1/requests를 사용하세요.')
    def recognize(self, *args, **kwargs):
        raise ValueError('음성 입력은 앱 또는 파이 음성 프로그램을 사용하세요.')
    def speak(self, *args, **kwargs):
        raise ValueError('음성 출력은 앱 또는 파이 음성 프로그램을 사용하세요.')
    def close(self):
        pass

SIM=Simulation(); SERVICES=Services(); TOKEN=secrets.token_urlsafe(24); MUTATION_LOCK=threading.RLock()

class Handler(BaseHTTPRequestHandler):
    def send(self, data, status=200, mime='application/json; charset=utf-8'):
        body=json.dumps(data,ensure_ascii=False).encode() if isinstance(data,dict) else data
        self.send_response(status);self.send_header('Content-Type',mime);self.send_header('Content-Length',str(len(body)));self.send_header('Cache-Control','no-store');self.end_headers();self.wfile.write(body)
    def do_GET(self):
        if self.path=='/':self.send((HERE/'index.html').read_text().replace('__TOKEN__',TOKEN).encode(),mime='text/html; charset=utf-8')
        elif self.path=='/room.js':self.send((HERE/'room.js').read_bytes(),mime='text/javascript; charset=utf-8')
        elif self.path=='/api/state':self.send(SIM.snapshot())
        elif self.path.startswith('/audio/tts-'):
            name=self.path.removeprefix('/audio/')
            if '/' in name or not name.endswith('.wav'):self.send({'error':'잘못된 경로'},400);return
            path=HERE/'outputs'/name
            if path.is_file():self.send(path.read_bytes(),mime='audio/wav')
            else:self.send({'error':'음성 없음'},404)
        else:self.send({'error':'없는 경로'},404)
    def do_POST(self):
        # Keep model requests and state mutations serial while serving assets independently.
        with MUTATION_LOCK:
            self.handle_post()

    def handle_post(self):
        if self.headers.get('X-Sim-Token')!=TOKEN:self.send({'error':'이 페이지에서 다시 요청하세요.'},403);return
        try:
            n=int(self.headers.get('Content-Length','0'))
            if n<1 or n>8_000_000:raise ValueError('입력 크기 제한 초과')
            raw=self.rfile.read(n)
            if self.path=='/api/stt':
                path=HERE/'outputs'/f'input-{uuid.uuid4().hex}.wav';path.parent.mkdir(exist_ok=True)
                path.write_bytes(raw)
                try:text=SERVICES.recognize(path)
                finally:path.unlink(missing_ok=True)
                self.send({'text':text});return
            data=json.loads(raw)
            if self.path=='/api/analyze':
                text=data.get('text','').strip()
                if not text or len(text)>2000:raise ValueError('1~2000자의 입력 문장이 필요합니다.')
                SIM.draft=None
                if data.get('engine')=='paste':output=data['output'];source='수동 JSON — 모델 추론 아님';elapsed=None
                else:
                    start=time.perf_counter();reply=SERVICES.predict(data['engine'],text,SIM.context());elapsed=round(time.perf_counter()-start,2);output=reply['result'];source=data['engine']+' 학습 모델 (양자화 전)'
                try:message=SIM.accept(output,text)
                except Exception as error:
                    # Preserve worker diagnostics instead of validating its error envelope as intent JSON.
                    SIM.pending=None;SIM.draft=None
                    detail=output.get('error') if isinstance(output,dict) else None
                    self.send({'error':detail or str(error),'output':output,
                               'source':source,'state':SIM.snapshot()},400)
                    return
                self.send({'state':SIM.snapshot(),'output':output,'message':message,'source':source,'seconds_including_load':elapsed})
            elif self.path=='/api/scene':self.send({'message':SIM.set_scene(data['device'],data['value']),'state':SIM.snapshot()})
            elif self.path=='/api/apply':self.send({'message':SIM.apply(data['id']),'state':SIM.snapshot()})
            elif self.path=='/api/expire':SIM.pending=None;SIM.draft=None;self.send({'state':SIM.snapshot()})
            elif self.path=='/api/reset':SIM.reset();self.send({'state':SIM.snapshot()})
            elif self.path=='/api/tts':
                text=data.get('text','')
                if not isinstance(text,str) or not 0<len(text)<=1000:raise ValueError('읽을 문구 길이를 확인하세요.')
                result=SERVICES.speak(text);self.send({'audio':'/audio/'+Path(result['wav']).name})
            elif self.path=='/api/export':
                path=HERE/'outputs'/f'session-{uuid.uuid4().hex}.json';path.parent.mkdir(exist_ok=True);path.write_text(json.dumps(dict(SIM.snapshot(), events=SIM.events),ensure_ascii=False,indent=2)+'\n');self.send({'path':str(path)})
            else:self.send({'error':'없는 경로'},404)
        except Exception as e:self.send({'error':str(e),'state':SIM.snapshot()},400)
    def log_message(self,fmt,*args):print(fmt%args,flush=True)

def main():
    p=argparse.ArgumentParser();p.add_argument('--port',type=int,default=8765);args=p.parse_args()
    (HERE/'outputs').mkdir(exist_ok=True)
    server=ThreadingHTTPServer(('127.0.0.1',args.port),Handler)
    print(f'http://127.0.0.1:{args.port} 를 브라우저에서 여세요. 종료 Ctrl+C. 실제 기기 연결 없음.',flush=True)
    try:server.serve_forever()
    except KeyboardInterrupt:pass
    finally:SERVICES.close();server.server_close()
if __name__=='__main__':main()
