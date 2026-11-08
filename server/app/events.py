import asyncio
from contextlib import contextmanager

from .storage import identifier, iso


class EventBus:
    def __init__(self):
        self.subscribers = set()

    @contextmanager
    def subscribe(self, scope):
        queue = asyncio.Queue(maxsize=256)
        subscriber = (scope, queue)
        self.subscribers.add(subscriber)
        try:
            yield queue
        finally:
            self.subscribers.discard(subscriber)

    def publish(self, event_type, data, scope=None):
        event = {"event_id": identifier("evt"), "type": event_type,
                 "occurred_at": iso(), "data": data}
        for owner, queue in tuple(self.subscribers):
            if scope is not None and scope != owner:
                continue
            if queue.full():
                # A slow client must reconnect and reconcile through REST.
                while not queue.empty():
                    queue.get_nowait()
                queue.put_nowait(None)
                self.subscribers.discard((owner, queue))
            else:
                queue.put_nowait(event)
