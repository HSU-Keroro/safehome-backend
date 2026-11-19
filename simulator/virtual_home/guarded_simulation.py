"""Authoritative server-side control gate with explicit, fresh consent."""
import copy,time,uuid
import simulator_bridge as bridge
from simulator_voice_v6 import RoutineSimulation
from simulator_voice_v4 import DONE
from execution_guard import assess,fingerprint,unsupported_request,suggested_action
from routine_cleanup import reply
from dialogue_policy import followup,clarification
class GuardedSimulation(RoutineSimulation):
 def context(self):
  ctx=super().context()
  if self.pending and self.pending['proposal']['kind']=='clarify_device':ctx['pending_confirmation']=False
  return ctx
 def accept(self,output,text):
  bridge.base.validate_output(output);self.expire();self.spoken_override=None
  p=self.pending
  # Re-derive elliptical follow-ups from authoritative, unexpired server state.
  if p:
   resolved=followup(text,p['proposal'])
   if resolved:
    self.pending=None
    message=self.accept(resolved,text)
    if self.events:self.events[-1].update(raw_model_output=copy.deepcopy(output),backend_interpretation=resolved,backend_guard='contextual_followup')
    return message
   if p['proposal']['kind']=='clarify_device':
    if reply(text,p['proposal'])=='approve':
     self.spoken_override=p['question'];return p['question']
    if reply(text,p['proposal'])=='cancel':
     self.pending=None;self.draft=None;self.spoken_override='취소했어요. 기기 상태는 그대로예요.'
     return self.spoken_override
    self.pending=None
  choice=clarification(text,output)
  if choice:
   d,message=choice;self.draft=None
   self.pending={'question':message,'proposal':{'kind':'clarify_device','target':d},'expires_at':time.time()+60}
   self.spoken_override=message
   self.record({'input':text,'output':output,'simulation_message':message,'source':'orangepi','backend_guard':'device_clarification'})
   return message
  if p and p['proposal']['kind']=='guarded_control' and output['intent'] in {'confirm',None}:
   decision=reply(text,p['proposal']);self.draft=None
   if decision=='cancel':self.pending=None;message='취소했어요. 기기 상태는 그대로예요.'
   elif decision=='approve':
    self.pending=None;proposal=p['proposal']
    if fingerprint(self)!=proposal['expected']:message='점검 후 상태가 바뀌었어요. 요청을 다시 말씀해 주세요.'
    elif proposal['target']=='door' and proposal['action']=='lock' and self.door_open=='open':message='현관문이 열려 있어요. 먼저 문을 닫아 주세요.'
    else:
     self.draft=dict(kind='control',target=proposal['target'],action=proposal['action'],id=uuid.uuid4().hex,expires_at=time.time()+60)
     self.apply(self.draft['id']);message=DONE[proposal['target'],proposal['action']]
   else:message='실행하려면 네, 취소하려면 아니라고 말씀해 주세요.'
   self.spoken_override=message
   self.record({'time':time.strftime('%H:%M:%S'),'input':text,'output':output,'simulation_message':message,'source':'orangepi','backend_guard':'explicit_control_confirmation'})
   return message
  if output['intent']=='device_control':
   self.pending=None;self.draft=None
   mode,reason=assess(text,output)
   if mode=='unsupported':message=unsupported_request(text,output)['message']
   elif mode=='clarify':message='기기 이름과 켜기, 끄기 같은 동작을 다시 말씀해 주세요.'
   elif mode=='confirm':
    d=output['targets'][0];a=suggested_action(text,output) or output['action'];message=bridge.base.CONFIRMATION_QUESTIONS[d,a]
    self.pending={'question':message,'proposal':{'kind':'guarded_control','target':d,'action':a,'expected':fingerprint(self)},'expires_at':time.time()+60}
   else:return super().accept(output,text)
   self.spoken_override=message
   self.record({'time':time.strftime('%H:%M:%S'),'input':text,'output':output,'simulation_message':message,'source':'orangepi','backend_guard':reason,'backend_proposed_action':self.pending['proposal']['action'] if mode=='confirm' else None})
   return message
  return super().accept(output,text)
