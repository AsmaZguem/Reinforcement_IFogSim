import numpy as np

class TimeKeeper:
    def __init__(self):
        self._loops = {}
        self._tuple_cpu = {}

    def record_loop(self, loop_name: str, dt_s: float):
        self._loops.setdefault(loop_name, []).append(float(dt_s))

    def summary(self):
        out = {}
        for k, arr in self._loops.items():
            if not arr: continue
            a = np.array(arr, dtype=float)
            out[k] = dict(count=len(arr), avg_s=float(a.mean()), p95_s=float(np.percentile(a,95)))
        return out

    def record_tuple_cpu(self, tuple_name: str, duration_s: float):
        self._tuple_cpu.setdefault(tuple_name, []).append(float(duration_s))

    def tuple_cpu_summary(self):
        return {k: (sum(v)/len(v) if v else 0.0) for k, v in self._tuple_cpu.items()}
