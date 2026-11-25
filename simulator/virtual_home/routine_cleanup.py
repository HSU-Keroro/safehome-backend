"""Portable virtual-home routine planning. Standard library only; no model or hardware."""
import re
from status_summary import active, routine_overview
KEYS=('gas','heater','light','door','tv','air_conditioner','air_purifier','curtain','robot_vacuum')

def reply(text,proposal=None):
    from dialogue_policy import confirmation
    return confirmation(text,proposal)

# The app backend and this bridge read the identical policy file.
from routine_policy import state_key, describe, plan, apply
