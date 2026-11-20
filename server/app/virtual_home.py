"""Bridge to the existing 3D virtual home, shared with the Orange Pi client.

Fresh HTTP observations remain explicitly simulated. Never invent gas sensor
readings, auto-retry controls, or turn a network timeout into a success.
"""
import asyncio
from datetime import timedelta
from pathlib import Path

import httpx

from .devices import DeviceReport, OfflineDriver, unsuccessful
from .schemas import ALLOW, DEVICE_POLICY, GOALS, STATE_FIELDS
from .storage import identifier, iso, utcnow


class VirtualHomeDriver(OfflineDriver):
    def __init__(self, settings, transport=None):
        self.settings = settings
        self.token = Path(settings.bridge_token_file).expanduser().read_text().strip()
        if not self.token: raise ValueError('가정 시뮬레이터 인증 파일이 비어 있습니다.')
        self.client = httpx.AsyncClient(base_url=settings.bridge_url.rstrip('/'), timeout=settings.device_timeout,
            headers={'X-Sim-Token': self.token}, trust_env=False, follow_redirects=False, transport=transport)
        self.disconnect = None
        self.task = None
        self.operation_lock = asyncio.Lock()

    @staticmethod
    def reports(document):
        if document.get('evidence') != 'simulated' or not isinstance(document.get('revision'), str):
            raise ValueError('invalid virtual-home envelope')
        snapshot = document['snapshot']
        reports = []
        for device, spec in DEVICE_POLICY.items():
            state = {spec['field']: snapshot['devices'][device]}
            if device == 'gas': state['flame'] = snapshot['gas_flame']
            if device == 'door': state['door_open'] = snapshot['door_open']
            reports.append(DeviceReport(device_id=device, online=True, state=state, evidence='simulated'))
        return reports

    async def publish(self, document):
        reports = self.reports(document)  # validate whole snapshot before publishing any part
        for report in reports:
            await self.report(report)
        return reports

    async def snapshot(self):
        response = await self.client.get('/internal/v1/state')
        response.raise_for_status()
        document = response.json()
        self.reports(document)
        return document

    async def start(self, report, disconnect):
        await super().start(report, disconnect)
        self.disconnect = disconnect
        try:
            await self.publish(await self.snapshot())
        except (httpx.HTTPError, ValueError, KeyError, TypeError):
            await disconnect()
        self.task = asyncio.create_task(self.poll())

    async def poll(self):
        while True:
            await asyncio.sleep(self.settings.bridge_poll_seconds)
            try:
                async with self.operation_lock:
                    await self.publish(await self.snapshot())
            except (httpx.HTTPError, ValueError, KeyError, TypeError):
                await self.disconnect()

    async def execute(self, request_id, device_id, action):
        if action not in ALLOW.get(device_id, set()):
            return unsuccessful(device_id, 'INVALID_INPUT', '허용되지 않는 기기 동작입니다.')
        try:
            async with self.operation_lock:
                observed = await self.snapshot()
                if action == 'get_state':
                    document = observed
                else:
                    command_id = identifier('home')
                    body = {'command_id': command_id, 'request_id': request_id, 'device_id': device_id,
                            'action': action, 'revision': observed['revision'],
                            'expires_at': iso(utcnow() + timedelta(seconds=min(self.settings.device_timeout, 10)))}
                    response = await self.client.post('/internal/v1/command', json=body)
                    if response.status_code != 200:
                        try:
                            error = response.json()['error']
                            code, message = error['code'], error['message']
                            if not isinstance(code,str) or not isinstance(message,str): raise ValueError()
                        except (ValueError, KeyError, TypeError):
                            code, message = 'BRIDGE_REJECTED', '시뮬레이터가 요청을 처리하지 못했어요.'
                        return unsuccessful(device_id, code, message)
                    document = response.json()
                    if any(document.get(k) != body[k] for k in ['command_id','request_id','device_id','action']):
                        raise ValueError('command identity mismatch')
                reports = await self.publish(document)
                state = next(r.state for r in reports if r.device_id == device_id)
                if action != 'get_state' and state[STATE_FIELDS[device_id]] != GOALS[action]:
                    raise ValueError('goal mismatch')
                return {'device_id': device_id, 'status': 'observed' if action == 'get_state' else 'applied',
                        'state': state, 'evidence': 'simulated', 'error': None}
        except httpx.TimeoutException:
            return unsuccessful(device_id, 'DEVICE_TIMEOUT', '응답이 없어 실행 여부를 확인할 수 없어요.', 'timeout')
        except httpx.HTTPError:
            return unsuccessful(device_id, 'BRIDGE_OFFLINE', '가정 시뮬레이터에 연결할 수 없어요.')
        except (ValueError, KeyError, TypeError):
            return unsuccessful(device_id, 'DEVICE_OUTPUT_INVALID', '시뮬레이터 응답을 확인할 수 없어요.')

    async def close(self):
        if self.task:
            self.task.cancel()
            await asyncio.gather(self.task, return_exceptions=True)
        await self.client.aclose()
