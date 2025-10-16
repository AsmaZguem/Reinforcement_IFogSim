import simpy  # (not strictly needed here, but harmless)
from pathlib import Path

from topology.runtime import NodeRuntime
from topology.mobility import EdgeResourceCatalog, read_properties
from sim.trace import line


class Broker:
    def __init__(self, env, app_cfg, topo_cfg, cloud_mode: bool):
        self.env = env
        self.app = app_cfg
        self.topo = topo_cfg
        self.cloud_mode = cloud_mode

        self.nodes = {}
        self.cloud = None
        self.mobiles = []
        self.gateways = []
        self.proxies = []
        self.gw_by_mobile = {}

        self.migration_time_acc = 0.0
        self.cloud_cost = 0.0
        self.rate_per_mips = 0.1  # to mirror Java default

    def _mk_node(self, name: str, spec):
        n = NodeRuntime(self.env, name, spec.mips, spec.busyPower, spec.idlePower)
        n.up_bw_mbps = spec.upBwMbps
        n.down_bw_mbps = spec.downBwMbps
        n.broker = self
        n.cpu.broker = self       #
        self.nodes[name] = n
        return n


    def _set_coords_for(self, name: str, row: dict):
        node = self.nodes.get(name)
        if not node:
            return
        try:
            lat = row.get("latitude")
            lon = row.get("longitude")
            if lat is not None and lon is not None and str(lat) != "" and str(lon) != "":
                node.lat = float(lat)
                node.lon = float(lon)
        except Exception:
            # be forgiving: coords are optional
            pass

    def build_topology(self, locator_dir: str = "data"):
        props = read_properties(Path(locator_dir) / "config.properties")
        catalog = EdgeResourceCatalog(Path(locator_dir) / "edgeResources-melbCBD.csv", props)
        catalog.load()

        # 1) Cloud
        cloud_spec = self.topo.device_types["cloud"]
        if self.cloud is None:
            self.cloud = self._mk_node("cloud", cloud_spec)
        self.cloud.uplink_latency_ms = 0.0
        line("Child cloud\t----->\tParent None")

        # 2) Proxies
        proxy_spec = self.topo.device_types["proxy"]
        proxy_rows = list(catalog.proxies())
        if not proxy_rows:
            proxy_rows = [{"name": "proxy-server_0"}]

        for i, r in enumerate(proxy_rows):
            raw = r.get("name") or r.get("id") or f"proxy-server_{i}"
            name = str(raw)
            if not name.startswith("proxy"):
                name = f"proxy-server_{i}"
            p = self._mk_node(name, proxy_spec)
            p.attach_to(self.cloud)
            p.uplink_latency_ms = 100.0
            self._set_coords_for(name, r)
            self.proxies.append(p)
            line(f"Child {name}\t----->\tParent {self.cloud.name}")

        # 3) Gateways
        gw_spec = self.topo.device_types["gateway"]
        gw_rows = list(catalog.gateways())
        if not gw_rows:
            gw_rows = [{"name": "gateway_0", "parent": self.proxies[0].name}]

        for i, r in enumerate(gw_rows):
            raw = r.get("name") or r.get("id") or f"gateway_{i}"
            name = str(raw)
            if not name.startswith("gateway_"):
                name = f"gateway_{i}"

            parent_raw = r.get("parent") or r.get("parent_name") or r.get("proxy")
            if parent_raw and str(parent_raw).isdigit():
                parent_name = f"proxy-server_{int(parent_raw)}"
            else:
                parent_name = parent_raw or self.proxies[i % len(self.proxies)].name

            parent = self.nodes.get(parent_name, self.proxies[i % len(self.proxies)])

            g = self._mk_node(name, gw_spec)
            g.attach_to(parent)
            g.uplink_latency_ms = 4.0
            self._set_coords_for(name, r)
            self.gateways.append(g)
            line(f"Child {name}\t----->\tParent {parent.name}")

        return self
