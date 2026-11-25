"""Persisted settings for the shared home; changing settings never executes devices."""
from typing import Literal

from pydantic import Field, model_validator

from .schemas import StrictModel, ROUTINE_POLICIES

SAFE_ACTIONS = {
    'gas': 'close', 'heater': 'turn_off', 'door': 'lock', 'light': 'turn_off',
    'tv': 'turn_off', 'air_conditioner': 'turn_off', 'air_purifier': 'turn_off',
    'curtain': 'close', 'robot_vacuum': 'turn_off',
}
REQUIRED = {'gas': 'close', 'heater': 'turn_off', 'door': 'lock'}


class HomePreferences(StrictModel):
    routines: dict[Literal['leave_home', 'sleep'], dict[str, str]] = Field(
        default_factory=lambda: {name: dict(actions) for name, actions in ROUTINE_POLICIES.items()})
    voiceGuide: bool = True
    voiceSpeed: Literal['slow', 'normal', 'fast'] = 'normal'

    @model_validator(mode='after')
    def safe_routines(self):
        if set(self.routines) != {'leave_home', 'sleep'}:
            raise ValueError('Both routines are required')
        for actions in self.routines.values():
            if any(actions.get(device) != action for device, action in REQUIRED.items()):
                raise ValueError('Safety checks cannot be disabled')
            if any(SAFE_ACTIONS.get(device) != action for device, action in actions.items()):
                raise ValueError('Unsupported routine action')
        return self


def register(app, session, service):
    from fastapi import Depends

    @app.get('/api/v1/home-settings', response_model=HomePreferences, tags=['settings'])
    async def read_preferences(scope=Depends(session), svc=Depends(service)):
        async with svc.lock:
            return svc.store.home_preferences()

    @app.post('/api/v1/home-settings', response_model=HomePreferences, tags=['settings'])
    async def save_preferences(body: HomePreferences, scope=Depends(session), svc=Depends(service)):
        async with svc.lock:
            svc.store.save_home_preferences(body.model_dump())
            return body
