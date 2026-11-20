"""Runtime scope: 9 targets / 18 control pairs; model routine targets stay four."""
import json
from pathlib import Path
P=json.loads(Path(__file__).with_name('policy.json').read_text())
ALLOWED=P['allowed_control'];ROUTINE={'gas','heater','light','door'}
ACTIONS={d:{a:('on' if a=='turn_on' else 'off') for a in acts} for d,acts in ALLOWED.items()}
RUNTIME=json.loads(Path(__file__).with_name('device-policy.json').read_text())
ACTIONS={device:dict(spec['actions']) for device,spec in RUNTIME['devices'].items()}
NAMES={'light':'조명','gas':'가스 밸브','heater':'전열기구','door':'도어락','air_conditioner':'에어컨','tv':'TV','air_purifier':'공기청정기','curtain':'커튼','robot_vacuum':'로봇청소기'}
DESCRIPTIONS={'on':'켜져 있어요.','off':'꺼져 있어요.','open':'열려 있어요.','closed':'닫혀 있어요.','locked':'잠겨 있어요.','unlocked':'잠금 해제 상태예요.','cleaning':'청소 중이에요.','paused':'일시 정지 상태예요.','stopped':'현재 위치에 정지한 상태예요.','returning':'충전대로 복귀 중이에요.','docked':'충전대에서 대기 중이에요.'}
def validate(out):
 if not isinstance(out,dict) or set(out)!={'intent','needs_confirm','targets','action','response'}:raise ValueError('5필드 JSON이 필요합니다.')
 i,n,t,a,r=[out[k] for k in ['intent','needs_confirm','targets','action','response']]
 if i not in P['intents'] or type(n) is not bool or not isinstance(r,str) or not r.strip():raise ValueError('intent/needs_confirm/response 형식')
 if not isinstance(t,list) or any(not isinstance(x,str) or x not in ALLOWED for x in t) or len(set(t))!=len(t):raise ValueError('대상 형식')
 if a is not None and not isinstance(a,str):raise ValueError('동작 형식')
 if i=='device_control':ok=len(t)==1 and a in ALLOWED[t[0]]
 elif i=='device_status':ok=len(t)==1 and a is None and not n
 elif i in {'sleep','leave_home'}:ok=set(t)==ROUTINE and len(t)==4 and a is None
 elif i=='confirm':ok=not t and a in {'approve','cancel'} and not n
 elif i=='routine_result':ok=not t and a in {None,'sleep','leave_home'} and not n
 else:ok=not t and a is None and not n
 if not ok:raise ValueError('허용되지 않은 의도/대상/동작 조합')
 return out

from status_summary import describe as describe_overview

def install(base):
 base.validate_output=validate;base.NAMES=dict(NAMES);base.ACTIONS={k:dict(v) for k,v in ACTIONS.items()}
 base.LABELS.update(stopped='제자리 정지')
 base.CONFIRMATION_QUESTIONS={(d,a):P['standard_questions'][f'{d}/{a}'] for d,acts in ALLOWED.items() for a in acts}
