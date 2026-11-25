"""Separate launcher for the unchanged simulator. Loopback + SSH reverse forwarding."""
import argparse, hashlib, importlib.util, json, os, sys, time, re
from pathlib import Path
from http.server import ThreadingHTTPServer
H=Path(__file__).resolve().parent
SIMDIR=H/'assets'
sys.path.insert(0,str(SIMDIR))
spec=importlib.util.spec_from_file_location('safehome_original_sim',SIMDIR/'server.py')
base=importlib.util.module_from_spec(spec);spec.loader.exec_module(base)
from device9_policy import install
install(base)
CACHE={}
def revision():
    state=base.SIM.snapshot()
    return hashlib.sha256(json.dumps(state,sort_keys=True,ensure_ascii=False).encode()).hexdigest()
class Handler(base.Handler):
    def do_GET(self):
        if self.path=='/api/board/context':
            if self.headers.get('X-Sim-Token')!=base.TOKEN:self.send({'error':'인증 실패'},403);return
            with base.MUTATION_LOCK:self.send({'context':base.SIM.context(),'revision':revision()})
        elif self.path=='/api/state':
            with base.MUTATION_LOCK:self.send(base.SIM.snapshot())
        elif self.path=='/':
            # Add board event polling without touching the historical HTML file.
            poll="""<script>let boardLast='';setInterval(async()=>{try{const r=await fetch('/api/state');const s=await r.json();render(s);const ev=s.events?.at(-1);if(ev&&JSON.stringify(ev)!==boardLast){boardLast=JSON.stringify(ev);if(ev.source==='orangepi'){lastOutput=ev.output;message=ev.simulation_message;$('message').textContent=message;$('output').textContent=JSON.stringify(lastOutput,null,2);$('source').textContent='Orange Pi 양자화 모델';$('speakmodel').disabled=!lastOutput?.response;}}}catch(e){}},1000);</script>"""
            html=(SIMDIR/'index.html').read_text().replace('__TOKEN__',base.TOKEN).replace('</html>',poll+'</html>')
            html=html.replace("paused:'일시 정지'", "paused:'일시 정지',stopped:'제자리 정지'")
            html=html.replace("robot_vacuum:['start','pause','return_to_base']", "robot_vacuum:['start','pause','stop','turn_off','return_to_base']")
            html=html.replace("start:'청소 시작'", "stop:'현재 위치 정지',start:'청소 시작'")
            html=html.replace('새 5종은 직접 조작·설명용 JSON으로 시험할 수 있어요. 현재 학습 모델은 기존 4종용이며, 새 기기 음성 요청은 추가 학습 후 연결합니다.', '앱과 Orange Pi의 요청을 같은 가상기기 상태에 반영합니다.')
            html=html.replace('주력 Qwen3-1.7B · 676 · 기존 4종', 'Mac 구모델 시험용 · 보드 모델 선택 아님')
            html=html.replace('id="record"', 'id="record" hidden')
            html=re.sub(r'<option value="(?:llama|qwen)">.*?</option>', '', html)
            html=html.replace('</details><label for="engine">', '<button class="scene-toggle secondary" data-device="robot_vacuum" data-value="stopped">로봇청소기 현재 위치 정지</button><button class="scene-toggle secondary" data-device="robot_vacuum" data-value="off">로봇청소기 전원 끄기</button></details><label for="engine">')
            html=html.replace('<h2>나의 작은 집</h2>', '<h2>우리 집</h2>')
            html=html.replace('<div class="muted">기존 4종 + 에어컨 · TV · 공기청정기 · 커튼 · 로봇청소기</div>', '')
            html=html.replace('<button id="camera-reset" class="secondary">기본 시점</button>', '<div><button id="scene-focus" class="secondary">크게 보기</button><button id="camera-reset" class="secondary">기본 시점</button></div>')
            html=html.replace('<script src="/room.js"></script>', '<script src="/navigation.js"></script><script src="/room.js"></script>')
            css='''<style>
            body{background:#f5f4ef;color:#303a34}main{max-width:1780px;padding:26px 32px}
            .layout{grid-template-columns:minmax(0,1fr) 340px;gap:22px}.scene{background:#f3f2ed;border-color:#e1dfd6;border-radius:16px}
            #room{height:780px}.scenehead{left:26px;top:24px}.scenehead h2{font-size:24px;letter-spacing:-.8px}.eyebrow{font-size:10px;letter-spacing:2.2px;color:#8b9085}
            .tag{box-shadow:0 2px 8px #2e372612;background:#fffffff2;border:1px solid #e4e3d9;border-radius:6px;padding:6px 9px;color:#777f72;font-size:10px}
            .tag b{font-size:12px;font-weight:600;color:#404d42}.tag.active{border-color:#b7c3ae}.tag.active b{color:#5c7457}
            .scenebottom{color:#8b9085;bottom:22px}body.scene-focus header,body.scene-focus .controls,body.scene-focus main>section{display:none}body.scene-focus main{max-width:none;padding:20px}body.scene-focus .layout{grid-template-columns:1fr}body.scene-focus .scene{position:relative;top:0}body.scene-focus #room{height:calc(100vh - 40px);min-height:560px}.scene button{background:#e9e9e0;color:#55624e}
            @media(min-width:1500px){#room{height:850px}}@media(max-width:1100px){main{padding:20px}.layout{grid-template-columns:minmax(0,1fr) 300px}#room{height:680px}}
            @media(max-width:850px){.layout{grid-template-columns:1fr}.scene{position:relative;top:0}#room{height:650px}}@media(max-width:540px){main{padding:12px}#room{height:540px}}
            </style>'''
            html=html.replace('</style>', '</style>'+css,1)
            self.send(html.encode(),mime='text/html; charset=utf-8')
        elif self.path in ('/room.js','/navigation.js'):
            source=(H/self.path[1:]).read_text()
            self.send(source.encode(),mime='text/javascript; charset=utf-8')
        else:super().do_GET()
    def handle_post(self):
        if self.path!='/api/board/result':return super().handle_post()
        if self.headers.get('X-Sim-Token')!=base.TOKEN:self.send({'error':'인증 실패'},403);return
        try:
            n=int(self.headers.get('Content-Length','0'))
            if not 0<n<20000:raise ValueError('입력 크기')
            d=json.loads(self.rfile.read(n));ident=d.get('request_id')
            if not isinstance(ident,str) or not 1<=len(ident)<=100:raise ValueError('request_id')
            if ident in CACHE:self.send(CACHE[ident]);return
            if d.get('revision')!=revision():self.send({'error':'시뮬레이터 문맥/상태가 바뀌었습니다. 다시 요청하세요.'},409);return
            out=d['output'];text=d['text']
            if not isinstance(text,str) or not 0<len(text)<=2000:raise ValueError('입력 문장')
            if not isinstance(out,dict):raise ValueError('판단 객체')
            targets=out.get('targets')
            if not isinstance(targets,list) or any(not isinstance(t,str) or t not in base.NAMES for t in targets):raise ValueError('지원하지 않는 기기입니다.')
            base.validate_output(out)
            message=base.SIM.accept(out,text)
            base.SIM.events[-1]['source']='orangepi'
            if out['intent']=='device_status':
                target=out['targets'][0];state=base.SIM.snapshot()
                spoken=f"가상 {base.NAMES[target]} 상태는 {base.LABELS[state['devices'][target]]}입니다."
                if target=='door':spoken+=f" 문은 {base.LABELS[state['door_open']]} 상태입니다."
                if target=='gas':spoken+=f" 가스불은 {base.LABELS[state['gas_flame']]} 상태입니다."
            elif out['intent']=='routine_result':spoken=message
            elif base.SIM.pending:spoken=base.SIM.pending['question']
            elif base.SIM.draft:spoken='요청을 해석했어요. 맥 화면에서 확인한 뒤 가상 적용 버튼을 눌러 주세요.'
            elif out['intent']=='confirm' and out['action']=='cancel':spoken='제안을 취소했어요.'
            else:spoken=out['response']
            result={'message':message,'spoken':spoken,'state':base.SIM.snapshot(),'request_id':ident}
            CACHE[ident]=result
            if len(CACHE)>100:del CACHE[next(iter(CACHE))]
            self.send(result)
        except (ValueError,KeyError,TypeError) as e:self.send({'error':str(e)},400)
def main():
    ap=argparse.ArgumentParser();ap.add_argument('--port',type=int,default=8766);args=ap.parse_args()
    server=ThreadingHTTPServer(('127.0.0.1',args.port),Handler)
    token_path=H/'bridge-token'
    if token_path.exists():base.TOKEN=token_path.read_text().strip()
    else:
        fd=os.open(token_path,os.O_WRONLY|os.O_CREAT|os.O_EXCL,0o600)
        with os.fdopen(fd,'w') as f:f.write(base.TOKEN)
    print(f'http://127.0.0.1:{args.port} — 보드 연결 대기, 제어는 화면 수동 적용',flush=True)
    try:server.serve_forever()
    finally:server.server_close()
if __name__=='__main__':main()
