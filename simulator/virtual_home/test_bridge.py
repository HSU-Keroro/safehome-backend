"""Packaged bridge round trip using an isolated scene, token and ephemeral port."""
import json
import os
from pathlib import Path
import shutil
import socket
import subprocess
import sys
import tempfile
import time
import unittest
import urllib.error
import urllib.request
from datetime import datetime, timedelta, timezone


class BridgeTest(unittest.TestCase):
    def test_scene_policy_and_duplicate_command(self):
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp) / 'bridge'
            shutil.copytree(Path(__file__).parent, folder,
                            ignore=shutil.ignore_patterns('__pycache__', 'bridge-token', 'initial-state.json'))
            with socket.socket() as sock:
                sock.bind(('127.0.0.1', 0)); port = sock.getsockname()[1]
            env = dict(os.environ, SAFEHOME_SIM_PORT=str(port))
            with (folder / 'server.log').open('wb') as log:
                proc = subprocess.Popen([sys.executable, str(folder / 'device9_server.py')],
                                        cwd=folder, env=env, stdout=log, stderr=log)
            base = f'http://127.0.0.1:{port}'
            try:
                for _ in range(80):
                    if proc.poll() is not None:
                        self.fail((folder / 'server.log').read_text())
                    try:
                        urllib.request.urlopen(base + '/api/state', timeout=.2).close(); break
                    except OSError:
                        time.sleep(.05)
                else:
                    self.fail('bridge did not become ready')
                token = (folder / 'bridge-token').read_text().strip()

                def call(path, body=None, auth=True):
                    headers = {'X-Sim-Token': token} if auth else {}
                    data = None if body is None else json.dumps(body).encode()
                    with urllib.request.urlopen(urllib.request.Request(base + path, data=data, headers=headers), timeout=2) as r:
                        return json.load(r)

                with self.assertRaises(urllib.error.HTTPError) as failed:
                    call('/internal/v1/state', auth=False)
                self.assertEqual(failed.exception.code, 403)
                # Manual scene setup may turn a device on; backend command permission stays restricted.
                call('/api/scene', {'device': 'light', 'value': 'on'})
                state = call('/internal/v1/state')
                command = dict(command_id='check-1', request_id='request-1', device_id='light', action='turn_off',
                               revision=state['revision'], expires_at=(datetime.now(timezone.utc) + timedelta(seconds=5)).isoformat())
                first = call('/internal/v1/command', command)
                self.assertEqual(first['snapshot']['devices']['light'], 'off')
                self.assertEqual(call('/internal/v1/command', command), first)
                with self.assertRaises(urllib.error.HTTPError) as failed:
                    call('/internal/v1/command', dict(command, command_id='check-2', device_id='gas', action='open'))
                self.assertEqual(failed.exception.code, 422)
                with urllib.request.urlopen(base + '/') as r:
                    self.assertIn('우리 집', r.read().decode())
            finally:
                proc.terminate(); proc.wait(timeout=5)


if __name__ == '__main__':
    unittest.main()
