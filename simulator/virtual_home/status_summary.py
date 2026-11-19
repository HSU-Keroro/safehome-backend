"""Grouped speech from actual simulator state; never infers health or controls devices."""
def subject(names):
 last=names[-1][-1]
 particle='이' if '가'<=last<='힣' and (ord(last)-0xAC00)%28 else '가'
 return ', '.join(names)+particle+' '

NAMES={'light':'조명','heater':'전열기구','air_conditioner':'에어컨','tv':'TV','air_purifier':'공기청정기'}
def describe(state,extra_only=False):
 d=state['devices'];parts=[]
 if not extra_only:
  parts.append('가스 밸브는 '+('열려 있어요.' if d['gas']=='open' else '닫혀 있어요.'))
  if state.get('gas_flame')=='on':parts.append('가스 불도 켜져 있어요.')
  if state.get('door_open')=='open':parts.append('현관문이 열려 있어요. 도어락은 '+('잠금 상태예요.' if d['door']=='locked' else '잠금 해제 상태예요.'))
  else:parts.append('도어락은 '+('잠겨 있어요.' if d['door']=='locked' else '잠금 해제 상태예요.'))
 names={k:v for k,v in NAMES.items() if not extra_only or k not in {'light','heater'}}
 for value,ending in [('on','켜져 있어요.'),('off','꺼져 있어요.')]:
  group=[v for k,v in names.items() if d[k]==value]
  if group:parts.append(subject(group)+ending)
 parts.append('커튼은 '+('열려 있어요.' if d['curtain']=='open' else '닫혀 있어요.'))
 label={'cleaning':'청소 중이에요.','paused':'잠시 멈춰 있어요.','stopped':'현재 위치에 멈춰 있어요.','off':'꺼져 있어요.','returning':'충전대로 돌아가고 있어요.','docked':'충전대에서 대기 중이에요.'}[d['robot_vacuum']]
 parts.append('로봇청소기는 '+label)
 return ' '.join(parts)

def routine_context(text):
 import re
 return bool(re.search(r'자기\s*전|자려고|취침|잠들기\s*전|외출|나가기\s*전',text))

def active(state,extra_only=False):
 """Routine speech omits inactive equipment, closed curtains and secured doors."""
 d=state['devices'];parts=[]
 if not extra_only:
  if d['gas']=='open':parts.append('가스 밸브가 열려 있어요.')
  if state.get('gas_flame')=='on':parts.append('가스 불이 켜져 있어요.')
  if state.get('door_open')=='open':parts.append('현관문이 열려 있어요.')
  if d['door']=='unlocked':parts.append('도어락이 잠금 해제 상태예요.')
 group=[v for k,v in NAMES.items() if d[k]=='on' and (not extra_only or k not in {'light','heater'})]
 if group:parts.append(subject(group)+'켜져 있어요.')
 if d['robot_vacuum']=='cleaning':parts.append('로봇청소기가 청소 중이에요.')
 elif d['robot_vacuum']=='returning':parts.append('로봇청소기가 충전대로 돌아가고 있어요.')
 return ' '.join(parts)

def routine_overview(state):
 return active(state) or '현재 켜진 기기나 안전 확인이 필요한 항목은 없어요.'
