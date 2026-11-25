"""Isolated 9-device adapter using the unchanged historical simulator assets."""
import json,os
from pathlib import Path
from http.server import ThreadingHTTPServer
import simulator_bridge as bridge
from direct_handler import DirectSimulation as RoutineSimulation
from direct_handler import Handler
H=Path(__file__).resolve().parent

def main():
 import scene_setup;scene_setup.install(bridge.base,RoutineSimulation)  # 3D 직접 설정만 전체 상태 허용
 sim=RoutineSimulation();p=H/'initial-state.json'
 if p.exists():
  s=json.loads(p.read_text());sim.devices=s['devices'];sim.flame=s['gas_flame'];sim.door_open=s['door_open'];sim.results=s.get('results',[]);sim.events=s.get('events',[])
 sim.pending=None;sim.draft=None;bridge.base.SIM=sim
 token=H/'bridge-token'
 if token.exists():bridge.base.TOKEN=token.read_text().strip()
 else:
  fd=os.open(token,os.O_WRONLY|os.O_CREAT|os.O_EXCL,0o600)
  with os.fdopen(fd,'w') as f:f.write(bridge.base.TOKEN)
 server=ThreadingHTTPServer(('127.0.0.1',int(os.environ.get('SAFEHOME_SIM_PORT','8766'))),Handler)
 print('http://127.0.0.1:8766 — 앱·Orange Pi 공통 상태 / 9기기·18동작',flush=True)
 try:server.serve_forever()
 finally:server.server_close()
if __name__=='__main__':main()
