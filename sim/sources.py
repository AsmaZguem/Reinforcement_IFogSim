import simpy
from typing import Optional

class SensorSource:
    def __init__(
        self,
        env: simpy.Environment,
        period_s: float,
        app_id: str,
        mobile_id: int,
        send_fn,
        timekeeper,
        max_loops: Optional[int] = None,   # <-- au lieu de int | None
        start_at: float = 0.0,             # décalage optionnel de démarrage
        done_event: Optional[simpy.events.Event] = None,  # signal de fin
    ):
        self.env = env
        self.period = float(period_s)
        self.app_id = app_id
        self.mobile_id = mobile_id
        self.send_fn = send_fn
        self.tk = timekeeper
        self.seq = 0
        self.max_loops = max_loops
        self.start_at = float(start_at)
        self.done_event = done_event

    def run(self):
        # éventuel décalage de départ
        if self.start_at > 0:
            yield self.env.timeout(self.start_at)

        sent = 0
        while True:
            # arrêt propre si on a un quota de messages
            if self.max_loops is not None and sent >= self.max_loops:
                if self.done_event is not None and not self.done_event.triggered:
                    self.done_event.succeed()
                break

            trace_id = f"{self.app_id}:{self.mobile_id}:{self.seq}"
            # exécuter la chaîne applicative
            yield self.env.process(self.send_fn(trace_id))
            self.seq += 1
            sent += 1

            # attendre jusqu’à la prochaine émission
            yield self.env.timeout(self.period)

