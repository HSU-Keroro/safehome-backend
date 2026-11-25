"""Short-lived phone audio ownership. No device/model operations or DB changes."""
import time
from pydantic import BaseModel, ConfigDict, Field
from .errors import DomainError


class Owner(BaseModel):
    model_config = ConfigDict(extra='forbid', strict=True)
    owner: str = Field(min_length=8, max_length=100, pattern=r'^[A-Za-z0-9_-]+$')


class InputLease:
    def __init__(self, clock=time.monotonic, ttl=10):
        self.clock, self.ttl = clock, ttl
        self.scopes = {}

    def state(self, scope):
        value = self.scopes.setdefault(scope, dict(owner=None, expires=0, ack=None, board_seen=None))
        if value['expires'] <= self.clock():
            value.update(owner=None, expires=0, ack=None)
        return value

    def status(self, scope, board=False):
        value = self.state(scope)
        if board:
            value['board_seen'] = self.clock()
        return dict(active=value['owner'] is not None, owner=value['owner'],
                    acknowledged=value['owner'] is not None and value['ack'] == value['owner'],
                    remaining_seconds=max(0, value['expires'] - self.clock()),
                    board_present=value['board_seen'] is not None and self.clock() - value['board_seen'] < 3)

    def claim(self, scope, owner):
        value = self.state(scope)
        if value['owner'] not in {None, owner}:
            raise DomainError(409, 'AUDIO_BUSY', '다른 휴대폰이 음성을 사용 중이에요.')
        value.update(owner=owner, expires=self.clock() + self.ttl)
        return self.status(scope)

    def acknowledge(self, scope, owner):
        value = self.state(scope)
        if value['owner'] == owner:
            value['ack'] = owner
        return self.status(scope)

    def release(self, scope, owner):
        value = self.state(scope)
        if value['owner'] == owner:
            value.update(owner=None, expires=0, ack=None)
        return self.status(scope)


def register(app, session):
    from fastapi import Depends
    lease = InputLease()
    app.state.input_lease = lease

    @app.get('/api/v1/audio/input-lease', tags=['voice'])
    async def status(board: bool = False, scope=Depends(session)):
        return lease.status(scope, board)

    @app.post('/api/v1/audio/input-lease', tags=['voice'])
    async def claim(body: Owner, scope=Depends(session)):
        return lease.claim(scope, body.owner)

    @app.post('/api/v1/audio/input-lease/ack', tags=['voice'])
    async def acknowledge(body: Owner, scope=Depends(session)):
        return lease.acknowledge(scope, body.owner)

    @app.post('/api/v1/audio/input-lease/release', tags=['voice'])
    async def release(body: Owner, scope=Depends(session)):
        return lease.release(scope, body.owner)
