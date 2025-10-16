import csv
from pathlib import Path
from typing import Dict, List
import simpy

from sim.trace import line, tline
from sim.network import _hop_bandwidth_Bps
import sim.network as net


def read_properties(path: Path) -> Dict[str, int]:
    levels = {}
    if not path.exists():
        return {"Cloud": 0, "Proxy": 1, "Gateway": 2, "User": 3}
    with open(path, encoding="utf-8") as f:
        for s in f:
            s = s.strip()
            if not s or s.startswith("#"):
                continue
            if "=" in s:
                k, v = s.split("=", 1)
                k, v = k.strip(), v.strip()
                try:
                    levels[k] = int(v)
                except:
                    pass
    levels.setdefault("Cloud", 0)
    levels.setdefault("Proxy", 1)
    levels.setdefault("Gateway", 2)
    levels.setdefault("User", 3)
    return levels


class EdgeResourceCatalog:
    def __init__(self, csv_path: Path, level_map: Dict[str, int]):
        self.csv_path = csv_path
        self.level_map = level_map
        self.rows = []

    def load(self):
        with open(self.csv_path, newline="", encoding="utf-8") as f:
            rdr = csv.DictReader(f)
            for row in rdr:
                self.rows.append({(k or "").lower(): (v.strip() if isinstance(v, str) else v)
                                  for k, v in row.items()})

    def _is_level(self, r: dict, target: str) -> bool:
        if "level" in r and str(r["level"]).isdigit():
            return int(r["level"]) == self.level_map.get(target)
        for key in ("type", "label"):
            if key in r and r[key]:
                v = r[key].lower()
                if target.lower() in v:
                    return True
        return False

    def clouds(self):
        return (r for r in self.rows if self._is_level(r, "Cloud"))

    def proxies(self):
        return (r for r in self.rows if self._is_level(r, "Proxy"))

    def gateways(self):
        return (r for r in self.rows if self._is_level(r, "Gateway"))


def _nearest_gateway(lat: float, lon: float, broker):
    """Find the nearest gateway by Euclidean distance over lat/lon.
       Skips gateways without coordinates and falls back to first gateway."""
    best, best_d2 = None, float("inf")
    for g in broker.gateways:
        lat_g = getattr(g, "lat", None)
        lon_g = getattr(g, "lon", None)
        if lat_g is None or lon_g is None:
            continue
        d2 = (lat - lat_g) ** 2 + (lon - lon_g) ** 2
        if d2 < best_d2:
            best, best_d2 = g, d2
    return best or (broker.gateways[0] if broker.gateways else None)


class MobilityManager:
    def __init__(self, env: simpy.Environment, data_dir: str, module_size_units: int = 400):
        """
        module_size_units: iFogSim-style size for NetworkUsageMonitor (e.g., 200 + 200)
        """
        self.env = env
        self.dir = Path(data_dir)
        self.events_by_mobile: Dict[int, List[tuple]] = {}
        self.cluster_latency_s = 0.002
        self.module_size_units = module_size_units
        self.module_size_bytes = self.module_size_units * (1000000 / 8)
        self.migration_count = 0

    def load_random_paths(self, number_of_mobiles: int, broker=None, dt_s: float = 1.0):
        self.events_by_mobile.clear()
        for mid in range(number_of_mobiles):
            path = self.dir / f"random_usersLocation-melbCBD_{mid+1}.csv"
            ev = []
            if path.exists():
                with open(path, newline="", encoding="utf-8") as f:
                    rdr = csv.DictReader(f)
                    cols = {c.strip().lower() for c in (rdr.fieldnames or [])}
                    if {"time", "gateway"}.issubset(cols):
                        # ready-made (time, gateway) trace
                        for row in rdr:
                            t = float(row.get("Time") or row.get("time"))
                            gw = (row.get("Gateway") or row.get("gateway") or "").strip()
                            if gw:
                                ev.append((t, gw))
                    elif {"latitude", "longitude"}.issubset(cols) and broker is not None:
                        # convert lat/lon to nearest gateway at fixed dt
                        t = 0.0
                        last_name = None
                        for row in rdr:
                            lat = float(row.get("Latitude") or row.get("latitude"))
                            lon = float(row.get("Longitude") or row.get("longitude"))
                            gw = _nearest_gateway(lat, lon, broker)
                            if not gw:
                                continue
                            if last_name is None or gw.name != last_name:
                                ev.append((t, gw.name))
                                last_name = gw.name
                            t += dt_s
            if not ev:
                ev = [(0.0, "gateway_0")]
            # ensure chronological order and dedup consecutive same-time events
            ev.sort(key=lambda x: x[0])
            dedup, last_t = [], None
            for (t, gw) in ev:
                if last_t is None or abs(t - last_t) > 1e-9:
                    dedup.append((t, gw))
                    last_t = t
            self.events_by_mobile[mid] = dedup
            line(f"The Mobility dataset used in this simulation for user: {mid+1} is: .\\dataset\\random_usersLocation-melbCBD_{mid+1}.csv")

    def schedule(self, broker, cluster_latency_ms: float = 2.0):
        self.cluster_latency_s = cluster_latency_ms / 1000.0
        if not self.events_by_mobile:
            # pass broker so lat/lon traces can map to gateways if needed
            self.load_random_paths(number_of_mobiles=len(broker.mobiles), broker=broker)
        for mid, events in self.events_by_mobile.items():
            self.env.process(self._handover(mid, events, broker))

    def _get_common_ancestor(self, a, b):
        path_a = set()
        current = a
        while current:
            path_a.add(current)
            current = current.parent
        current = b
        while current:
            if current in path_a:
                return current
            current = current.parent
        return None

    def _get_up_delay(self, source, ancestor, size_bytes: float) -> float:
        delay = 0.0
        current = source
        while current != ancestor:
            bw_Bps = _hop_bandwidth_Bps(current, current.parent)
            delay += size_bytes / bw_Bps
            current = current.parent
        return delay

    def _get_down_delay(self, dest, ancestor, size_bytes: float) -> float:
        delay = 0.0
        current = dest
        while current != ancestor:
            bw_Bps = _hop_bandwidth_Bps(current.parent, current)
            delay += size_bytes / bw_Bps
            current = current.parent
        return delay

    def _handover(self, mid: int, events, broker):
        last_print_t = None

        # Use PHYSICAL bytes for time calculation from initialized value
        module_size_bytes = self.module_size_bytes  # Use the pre-calculated value (~50MB)

        for (t, gw_name) in events:
            if self.env.now < t:
                yield self.env.timeout(t - self.env.now)
            if last_print_t is None or abs(self.env.now - last_print_t) > 1e-9:
                tline(self.env.now, f"Starting Mobility Management for mobile_{mid}")
                last_print_t = self.env.now

            new_gw = broker.nodes.get(gw_name) \
                    or next((g for g in broker.gateways if g.name == gw_name), None) \
                    or broker.gateways[mid % len(broker.gateways)]

            mob = broker.mobiles[mid]
            old_gw = mob.parent

            if old_gw is not new_gw and old_gw and new_gw:
                lca = self._get_common_ancestor(old_gw, new_gw)
                if lca:
                    # 1) Accurate physical time
                    up_delay = self._get_up_delay(old_gw, lca, module_size_bytes)
                    down_delay = self._get_down_delay(new_gw, lca, module_size_bytes)
                    migration_time = up_delay + down_delay

                    if migration_time > 0:
                        yield self.env.timeout(migration_time)
                        broker.migration_time_acc += migration_time
                        self.migration_count += 1

                        # 2) iFogSim-style network usage: latency × module_size_units (NOT bytes)
                        net.NETWORK_USAGE += migration_time * self.module_size_units

                # cluster coordination latency overhead
                yield self.env.timeout(self.cluster_latency_s)
                broker.migration_time_acc += self.cluster_latency_s

                # re-attach
                mob.parent = new_gw
                broker.gw_by_mobile[mid] = new_gw
                line(f"Child mobile_{mid}\t----->\tParent {new_gw.name}")
