import json
import httpx
import pytest
from app.config import Settings
from app.virtual_home import VirtualHomeDriver
from app.devices import SimulatedDriver
from app.schemas import INITIAL_STATES
from conftest import submit, wait_for


def document():
    return {'revision': 'r1', 'evidence': 'simulated', 'snapshot': {
        'devices': {device: next(iter(state.values())) for device,state in INITIAL_STATES.items() if device!='gas_sensor'},
        'gas_flame': 'off', 'door_open': 'closed'}}


def config(tmp_path):
    token=tmp_path/'token';token.write_text('unit-only-token')
    return Settings(device_mode='virtual_home', bridge_token_file=str(token), bridge_poll_seconds=.01)


@pytest.mark.asyncio
async def test_read_and_control_share_authoritative_snapshot(tmp_path):
    state=document(); seen=[]; published=[]
    def handle(request):
        assert request.headers['X-Sim-Token']=='unit-only-token'
        if request.method=='POST':
            body=json.loads(request.content);seen.append(body)
            state['snapshot']['devices']['light']='off'
            return httpx.Response(200,json={**state,**{key:body[key] for key in ['request_id','command_id','device_id','action']}})
        return httpx.Response(200,json=state)
    driver=VirtualHomeDriver(config(tmp_path),transport=httpx.MockTransport(handle))
    async def report(value): published.append(value)
    async def disconnect(): pass
    await driver.start(report,disconnect)
    try:
        result=await driver.execute('req-home','light','turn_off')
        assert result['status']=='applied' and result['state']=={'power':'off'}
        assert seen[0]['revision']=='r1'
        assert next(r for r in published if r.device_id=='door').state['door_open']=='closed'
        assert not any(r.device_id=='gas_sensor' for r in published)
    finally: await driver.close()


@pytest.mark.asyncio
async def test_lost_control_response_is_timeout_and_not_retried(tmp_path):
    seen=[]
    def handle(request):
        if request.method=='POST':
            seen.append(request)
            raise httpx.ReadTimeout('lost reply',request=request)
        return httpx.Response(200,json=document())
    driver=VirtualHomeDriver(config(tmp_path),transport=httpx.MockTransport(handle))
    async def report(value): pass
    driver.report=report
    try:
        result=await driver.execute('req-timeout','light','turn_off')
        assert result['status']=='timeout' and result['evidence']=='unknown'
        assert len(seen)==1
    finally: await driver.close()


@pytest.mark.asyncio
async def test_malformed_or_mismatched_reply_is_not_success(tmp_path):
    def handle(request):
        if request.method=='POST':return httpx.Response(200,json={**document(),'command_id':'wrong'})
        return httpx.Response(200,json=document())
    driver=VirtualHomeDriver(config(tmp_path),transport=httpx.MockTransport(handle))
    async def report(value): pass
    driver.report=report
    try:
        result=await driver.execute('req-bad','light','turn_off')
        assert result['status']=='failed' and result['error']['code']=='DEVICE_OUTPUT_INVALID'
        assert (await driver.execute('req-forbidden','gas','open'))['status']=='failed'
    finally: await driver.close()


@pytest.mark.asyncio
async def test_disconnection_marks_devices_offline(tmp_path):
    def handle(request):raise httpx.ConnectError('offline',request=request)
    driver=VirtualHomeDriver(config(tmp_path),transport=httpx.MockTransport(handle));disconnected=[]
    async def report(value): raise AssertionError('Must not publish a made-up state')
    async def disconnect(): disconnected.append(True)
    await driver.start(report,disconnect)
    try:
        assert disconnected
        assert (await driver.execute('req-offline','light','get_state'))['error']['code']=='BRIDGE_OFFLINE'
    finally: await driver.close()


def test_open_door_requires_manual_closing_but_other_cleanup_can_finish(setup_app):
    driver=SimulatedDriver();driver.states['door']['door_open']='open'
    client,_,driver=setup_app(driver=driver)
    req=submit(client,{'type':'routine','name':'leave_home'})
    waiting=wait_for(client,req)
    assert waiting['status']=='awaiting_confirmation'
    assert '직접 닫아' in waiting['message']
    client.post(f'/api/v1/requests/{req}/confirmation',json={'decision':'approve'})
    result=wait_for(client,req,{'partial_success'})
    door=next(r for r in result['results'] if r['device_id']=='door')
    assert door['status']=='not_executed' and door['error']['code']=='DOOR_OPEN'
    assert not any(device=='door' and action=='lock' for _,device,action in driver.commands)
    assert driver.states['gas']['position']=='closed'


def test_closed_valve_does_not_hide_reported_flame(setup_app):
    driver=SimulatedDriver();driver.states['gas']={'position':'closed','flame':'on'}
    client,_,driver=setup_app(driver=driver)
    req=submit(client,{'type':'device','device_id':'gas','action':'close'})
    assert wait_for(client,req)['status']=='awaiting_confirmation'
    assert not any(action=='close' for _,_,action in driver.commands)


@pytest.mark.parametrize('url',['http://192.168.0.8:8766','https://127.0.0.1:8766','http://user:pass@127.0.0.1:8766','http://127.0.0.1:8766/path'])
def test_bridge_cannot_be_exposed_as_arbitrary_remote_url(url):
    with pytest.raises(ValueError):Settings(bridge_url=url)


def test_control_reply_with_flame_still_on_is_not_success(setup_app):
    class BadFlame(SimulatedDriver):
        async def execute(self, request_id, device_id, action):
            result=await super().execute(request_id, device_id, action)
            if device_id=='gas' and action=='close': result['state']['flame']='on'
            return result
    client,_,driver=setup_app(driver=BadFlame())
    req=submit(client,{'type':'device','device_id':'gas','action':'close'})
    wait_for(client,req)
    client.post(f'/api/v1/requests/{req}/confirmation',json={'decision':'approve'})
    result=wait_for(client,req,{'failed'})
    assert result['results'][0]['error']['code']=='DEVICE_OUTPUT_INVALID'
