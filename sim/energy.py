# sim/energy.py
class EnergyMeter:
    """
    Intègre l'énergie comme FogDevice.updateEnergyConsumption():
    E += P(u_last) * dt, avec P(u) = idle + (busy - idle) * u.
    On appelle accrue_until() à chaque changement d'utilisation (u) et à la fin.
    """
    def __init__(self, busy_watts: float, idle_watts: float):
        self.busy = float(busy_watts)
        self.idle = float(idle_watts)
        self.last_t = 0.0      # dernière horloge simpy
        self.last_u = 0.0      # dernière utilisation (0..1)
        self.energy_j = 0.0    # énergie cumulée (Joules)

    def accrue_until(self, now: float, u_current: float):
        """
        Intègre l'énergie sur [last_t, now] avec la puissance à u=last_u (piecewise constant),
        puis mémorise u_current pour le prochain intervalle.
        """
        dt = float(now) - float(self.last_t)
        if dt > 0.0:
            u = max(0.0, min(1.0, self.last_u))
            P = self.idle + (self.busy - self.idle) * u
            self.energy_j += P * dt
            self.last_t = float(now)
            self.last_u = float(u_current)
        else:
            # Pas d'avancement, on met juste à jour u si nécessaire
            self.last_u = float(u_current)

    def finalize(self, now: float):
        # Intègre le dernier segment jusqu'à now avec u=last_u
        self.accrue_until(now, self.last_u)
