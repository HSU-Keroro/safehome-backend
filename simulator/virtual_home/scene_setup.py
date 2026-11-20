"""Manual test-scene setup accepts every physical state; voice/app control permissions are unchanged.

Policy v2 narrowed the simulator's ACTIONS to the allowed controls (gas close, heater off, door lock).
The historical set_scene derived its allowed values from ACTIONS, so a tester could no longer prepare
"gas open / heater on / door unlocked" scenes. A person can always do those by hand in a real home,
so the 3D setup buttons may too. This never lets voice, the app or the model open/turn on/unlock.
"""
import time

SCENE_VALUES = {
    **{key: {'on', 'off'} for key in ('light', 'heater', 'air_conditioner', 'tv', 'air_purifier')},
    'gas': {'open', 'closed'}, 'door': {'locked', 'unlocked'}, 'curtain': {'open', 'closed'},
    'robot_vacuum': {'cleaning', 'paused', 'stopped', 'off', 'returning', 'docked'},
    'door_open': {'open', 'closed'},
}


def install(base, simulation_class):
    def set_scene(self, device, value):
        if device not in SCENE_VALUES or value not in SCENE_VALUES[device]:
            raise ValueError('허용되지 않은 가상 초기 상태')
        if device == 'door_open' and value == 'open' and self.devices['door'] == 'locked':
            raise ValueError('도어락이 잠겨 있습니다. 가상 잠금 해제 후 문을 여세요.')
        if device == 'door' and value == 'locked' and self.door_open == 'open':
            raise ValueError('문이 열려 있습니다. 가상 문을 닫은 뒤 잠그세요.')
        if device == 'door_open':
            self.door_open = value
        else:
            self.devices[device] = value
        if device == 'robot_vacuum':
            self.robot_return_at = time.time() + 4 if value == 'returning' else None
        self.pending = None; self.draft = None
        label = base.LABELS.get(value, value)
        message = f"가상환경 직접 설정: {'문' if device == 'door_open' else base.NAMES[device]} {label} (AI 명령 아님)"
        self.record({'time': time.strftime('%H:%M:%S'), 'source': 'manual_scene_setup', 'simulation_message': message})
        return message
    simulation_class.set_scene = set_scene
