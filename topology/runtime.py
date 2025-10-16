# topology/runtime.py
import simpy
from sim.energy import EnergyMeter
from sim.cpu import CpuServer

class NodeRuntime:
    def __init__(self, env: simpy.Environment, name: str, mips: float, busy_watts: float, idle_watts: float):
        self.env = env
        self.name = name
        self.energy = EnergyMeter(busy_watts, idle_watts)
        self.cpu = CpuServer(env, mips_total=mips, energy_meter=self.energy)
        self.parent = None
        self.children = []
        self.up_bw_mbps = 10000.0
        self.down_bw_mbps = 10000.0
        self.uplink_latency_ms = 0.0

    @property
    def load(self) -> float:
        # expose l’utilisation instantanée pour l’A2C (0..1)
        return getattr(self.cpu, "utilization", 0.0)

    def attach_to(self, parent: "NodeRuntime"):
        self.parent = parent
        if parent:
            parent.children.append(self)

 
    def finalize(self):
        self.energy.finalize(self.env.now)
        if hasattr(self.cpu, "finalize_billing"):
            self.cpu.finalize_billing(self.env.now)

