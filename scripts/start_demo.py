"""Run the real-Pi demo from Terminal, independently of the Codex app."""
from pathlib import Path
import argparse, json, os, signal, socket, subprocess, time, urllib.request

import shutil

ROOT = Path(__file__).resolve().parents[2]
p = argparse.ArgumentParser(description=__doc__)
p.add_argument('--board', required=True, help='SSH board host/IP (existing trusted host key required)')
p.add_argument('--ssh-user', default='orangepi')
p.add_argument('--host-key-alias', help='Use only when this alias is already registered in known_hosts')
p.add_argument('--voice-models', required=True, type=Path, help='Directory with sense-voice/ and tts-ko/')
p.add_argument('--voice-python', type=Path, help='Python environment with voice/requirements-api.txt installed')
p.add_argument('--device', help='Optional adb serial; otherwise use the only connected device')
p.add_argument('--no-open-ui', action='store_true')
p.add_argument('--check-only', action='store_true', help='Validate local prerequisites without starting services or contacting board')
args = p.parse_args()
BACKEND = ROOT / 'safehome-backend'
AI = ROOT / 'safehome-ai'
FRONTEND = ROOT / 'safehome-frontend'
OUT = BACKEND / '.tmp/demo'
PY = BACKEND / '.venv/bin/python'
VOICE_PY = args.voice_python or PY
HOUSE = BACKEND / 'simulator/virtual_home'
ADB = shutil.which('adb')
if not ADB and os.getenv('ANDROID_HOME'):
    candidate = Path(os.environ['ANDROID_HOME']) / 'platform-tools/adb'
    if candidate.is_file(): ADB = str(candidate)
required = [PY, VOICE_PY, HOUSE / 'device9_server.py', AI / 'serving/guarded_rkllm.py',
            FRONTEND / 'node_modules/.bin/expo', args.voice_models / 'sense-voice/model.int8.onnx',
            args.voice_models / 'sense-voice/tokens.txt', args.voice_models / 'tts-ko/model.onnx',
            args.voice_models / 'tts-ko/tokens.txt', args.voice_models / 'tts-ko/espeak-ng-data']
missing = [str(x) for x in required if not x.exists()]
if missing:
    p.error('Missing prerequisites: ' + ', '.join(missing))
if not shutil.which('ssh') or not shutil.which('ffmpeg'):
    p.error('ssh and ffmpeg must be available on PATH')
if args.check_only:
    print('Local paths ready. No services started; board, audio, and Python imports not tested.')
    raise SystemExit(0)
OUT.mkdir(parents=True, exist_ok=True)
children = {}
logs = {}


def occupied(port):
    with socket.socket() as s:
        s.settimeout(.3)
        return s.connect_ex(('127.0.0.1', port)) == 0


def start(name, command, cwd, env=None):
    log = (OUT / (name + '-terminal.log')).open('ab')
    logs[name] = log
    child = subprocess.Popen([str(x) for x in command], cwd=cwd, env=env,
                             stdin=subprocess.DEVNULL, stdout=log,
                             stderr=subprocess.STDOUT, start_new_session=True)
    children[name] = child
    manifest = {key: value.pid for key, value in children.items()}
    manifest.update(board=args.board, launcher_pid=os.getpid(), launched_from='Terminal', ai_mode='real_pi')
    (OUT / 'terminal-processes.json').write_text(json.dumps(manifest, indent=2))
    print(f'{name}: started ({child.pid})', flush=True)


def ready(url, seconds=60):
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        for name, child in children.items():
            if child.poll() is not None:
                raise RuntimeError(f'{name} stopped. Read {OUT / (name + "-terminal.log")}')
        try:
            with urllib.request.urlopen(url, timeout=1) as response:
                if response.status == 200:
                    return
        except OSError:
            time.sleep(.4)
    raise RuntimeError('Not ready: ' + url)


def stop_children():
    for child in reversed(list(children.values())):
        if child.poll() is None:
            os.killpg(child.pid, signal.SIGTERM)
    for child in children.values():
        try:
            child.wait(timeout=8)
        except subprocess.TimeoutExpired:
            os.killpg(child.pid, signal.SIGKILL)


try:
    for port in (8000, 8002, 8003, 8766, 18081, 18091):
        if occupied(port):
            raise RuntimeError(f'Port {port} is already in use. Existing service preserved; do not run twice.')
    start('house', [PY, HOUSE / 'device9_server.py'], HOUSE)
    ready('http://127.0.0.1:8766/api/state')
    ssh_alias = ['-o', 'HostKeyAlias=' + args.host_key_alias] if args.host_key_alias else []
    start('tunnel', ['ssh', '-n', '-o', 'BatchMode=yes', '-o', 'ConnectTimeout=5',
          '-o', 'StrictHostKeyChecking=yes', *ssh_alias,
          '-o', 'ExitOnForwardFailure=yes', '-o', 'ServerAliveInterval=15', '-o', 'ServerAliveCountMax=3',
          '-N', '-T', '-L', '127.0.0.1:18091:127.0.0.1:8081',
          '-R', '127.0.0.1:18000:127.0.0.1:8000', '-R', '127.0.0.1:18766:127.0.0.1:8766',
          f'{args.ssh_user}@{args.board}'], ROOT)
    ready('http://127.0.0.1:18091/v1/models')
    env = os.environ.copy()
    env.update(PYTHONPATH=str(AI),
               SAFEHOME_RKLLM_URL='http://127.0.0.1:18091/v1/chat/completions', SAFEHOME_INFERENCE_TIMEOUT='25')
    start('ai_adapter', [PY, '-m', 'uvicorn', 'serving.guarded_rkllm:app', '--host', '127.0.0.1', '--port', '8002'], AI, env)
    ready('http://127.0.0.1:8002/openapi.json')
    env = os.environ.copy()
    models = args.voice_models.resolve()
    env.update(SAFEHOME_STT_MODEL_PATH=str(models / 'sense-voice'), SAFEHOME_TTS_MODEL_PATH=str(models / 'tts-ko'))
    start('app_voice', [VOICE_PY, '-m', 'uvicorn', 'voice.api:create_app', '--factory',
          '--host', '127.0.0.1', '--port', '8003', '--workers', '1'], ROOT / 'safehome-ai', env)
    ready('http://127.0.0.1:8003/health')
    env = os.environ.copy()
    env.update(PYTHONPATH=os.pathsep.join([str(ROOT / 'safehome-backend/server'), str(ROOT / 'safehome-backend'),
               str(BACKEND / 'scripts')]),
               SAFEHOME_DEVICE_MODE='virtual_home', SAFEHOME_BRIDGE_URL='http://127.0.0.1:8766',
               SAFEHOME_BRIDGE_TOKEN_FILE=str(HOUSE / 'bridge-token'), SAFEHOME_BRIDGE_POLL_SECONDS='1',
               SAFEHOME_DB_PATH=str(OUT / 'demo.sqlite3'), SAFEHOME_API_TOKEN='',
               SAFEHOME_AI_URL='http://127.0.0.1:8002/internal/v1/interpret', SAFEHOME_MODEL_TIMEOUT='30',
               SAFEHOME_FRESHNESS_SECONDS='30', SAFEHOME_ONLINE_SECONDS='60', SAFEHOME_DIRECT_CONTROL='1',
               SAFEHOME_CONFIRMATION_SECONDS='30', SAFEHOME_SINGLE_ROUTINE_CONFIRM='1',
               SAFEHOME_VOICE_URL='http://127.0.0.1:8003', SAFEHOME_FFMPEG=shutil.which('ffmpeg'))
    start('backend', [PY, '-m', 'uvicorn', 'demo_api:app', '--host', '127.0.0.1', '--port', '8000'], ROOT / 'safehome-backend', env)
    ready('http://127.0.0.1:8000/health')
    env = os.environ.copy()
    env.pop('CI', None)
    env.update(EXPO_PUBLIC_API_URL='http://127.0.0.1:8000', EXPO_PUBLIC_WS_URL='ws://127.0.0.1:8000/api/v1/events', EXPO_PUBLIC_API_TOKEN='')
    start('metro', [ROOT / 'safehome-frontend/node_modules/.bin/expo', 'start', '--localhost', '--port', '18081'], ROOT / 'safehome-frontend', env)
    ready('http://localhost:18081/status')
    adb = ADB
    connected = subprocess.check_output([adb, 'devices'], text=True) if adb else ''
    devices = [line.split()[0] for line in connected.splitlines()[1:] if line.endswith('\tdevice')]
    serial = args.device or (devices[0] if len(devices) == 1 else None)
    if serial and serial in devices:
        for port in (8000, 18081):
            subprocess.run([adb, '-s', serial, 'reverse', f'tcp:{port}', f'tcp:{port}'], check=True)
        if not args.no_open_ui:
            subprocess.run([adb, '-s', serial, 'shell', 'am', 'start', '-a', 'android.intent.action.VIEW',
                            '-d', 'exp://127.0.0.1:18081', 'host.exp.exponent'], check=True)
    else:
        print('Phone is not connected. Pi audio/backend are ready; reconnect phone later.', flush=True)
    if not args.no_open_ui:
        subprocess.run(['open', 'http://127.0.0.1:8766'], check=True)
    print('\n시연 서버 준비 완료. 코덱스는 종료해도 됩니다.', flush=True)
    print('이 터미널 창은 유지하세요. Ctrl+C는 맥의 시연 서버를 종료합니다.', flush=True)
    print('파이 모델과 마이크 프로그램은 별도로 실행 중이어야 합니다.', flush=True)
    while True:
        for name, child in children.items():
            if child.poll() is not None:
                raise RuntimeError(f'{name} stopped. Check {OUT / (name + "-terminal.log")}')
        time.sleep(2)
except KeyboardInterrupt:
    print('\n맥 시연 서버를 종료합니다.', flush=True)
except Exception as error:
    print(f'\n실행 중단: {error}', flush=True)
    raise SystemExit(1)
finally:
    stop_children()
    for log in logs.values():
        log.close()
