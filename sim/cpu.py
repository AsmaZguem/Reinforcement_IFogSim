# sim/cpu.py
import simpy

class CpuServer:
    def __init__(self, env: simpy.Environment, mips_total: float, energy_meter):
        self.env = env
        self.mips_total = float(mips_total)
        self.energy = energy_meter
        self.broker = None                 # <— sera renseigné par Broker
        self.exec_acc_mips = 0.0
        self.utilization = 0.0
        self._active_fractions = []
        self._last_bill_t = 0.0           # <— horloge de la dernière facturation

    def _bill_until(self, now: float):
        """Réplique Java : cost += Δt * rate * u * mips_total, sur l’ancien u."""
        if not self.broker:
            return
        cloud = getattr(self.broker, "cloud", None)
        if not cloud or getattr(cloud, "cpu", None) is not self:
            return  # ne facture que le CPU du cloud
        dt = float(now) - float(self._last_bill_t)
        if dt > 0:
            rate = float(getattr(self.broker, "rate_per_mips", 0.0))
            u    = float(self.utilization)           # ancien u (comme Java)
            cap  = float(self.mips_total)
            self.broker.cloud_cost += dt * rate * u * cap
            self._last_bill_t = float(now)

    def _set_utilization(self, new_u: float):
        # 1) d’abord facturer l’intervalle [last_bill_t, now] avec l’ANCIEN u
        self._bill_until(self.env.now)

        # 2) énergie (déjà “façon Java”) + mise à jour u
        u_new = max(0.0, min(1.0, new_u))
        self.energy.accrue_until(self.env.now, u_new)
        self.utilization = u_new

    def exec(self, million_instructions: float, fraction: float = 1.0):
        frac = max(1e-9, min(1.0, float(fraction)))
        service_s = float(million_instructions) / (self.mips_total * frac)

        self._active_fractions.append(frac)
        u_after = min(1.0, self.utilization + frac)
        self._set_utilization(u_after)

        yield self.env.timeout(service_s)

        try:
            self._active_fractions.remove(frac)
        except ValueError:
            pass
        u_now = sum(self._active_fractions)
        self._set_utilization(u_now)

        self.exec_acc_mips += float(million_instructions)

    def finalize_billing(self, now: float):
        """Fermer le dernier segment de facturation jusqu’à now, avec u courant."""
        self._bill_until(now)
