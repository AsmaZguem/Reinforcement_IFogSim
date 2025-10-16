import simpy
from utils.routing import path_between
from sim.network import transmit
from sim.trace import line

class Pipeline:
    def __init__(self, env: simpy.Environment, app_cfg, topo_cfg, placement, sink):
        self.env = env
        self.app = app_cfg
        self.topo = topo_cfg
        self.place = placement
        self.sink = sink
        self.timekeeper = sink.timekeeper

    def _send_over_network(self, src_node, dst_node, bytes_size):
        if src_node is dst_node:
            # Pas de hop réseau, avance 0s
            return self.env.timeout(0)
        hops = path_between(src_node, dst_node)
        return self.env.process(transmit(self.env, hops, bytes_size))

    def _cpu_exec(self, node, mips, fraction=1.0):
        adjusted_mips = node.cpu.mips_total * fraction
        duration = mips / adjusted_mips
        return self.env.process(node.cpu.exec(mips, fraction=fraction))

    def run_sensor_chain(self, trace_id: str, mobile_node, mobile_id: int):
        start = self.env.now
        plan = self.place.place_for_mobile(mobile_id)
        client = mobile_node
        m1 = plan["m1"]
        m2 = plan["m2"]
        m3 = plan["m3"]
        fractions = plan.get("fractions", {"m1": 1.0, "m2": 1.0, "m3": 1.0})
        net_dur = {"up": 0.0, "all": 0.0}
        cpu_dur = {"client": 0.0, "fog": 0.0, "cloud": 0.0}

        energy = 0.0  # Nouveau : Énergie totale (seulement pour client, en Joules)

        def _is_fog(node):
            # treat gateway and proxy as fog. Cloud is cloud. Client is local.
            name = getattr(node, "name", "")
            if name == "cloud":
                return False
            if name.startswith("gateway_") or name.startswith("proxy"):
                return True
            return False

        def _classify_cpu(node, dt):
            nonlocal energy  # Declare energy as nonlocal to access the outer scope variable
            if node.name == "cloud":
                cpu_dur["cloud"] += dt
            elif node.name.startswith("mobile_"):
                cpu_dur["client"] += dt
                energy += dt * node.energy.busy  # Use node.energy.busy instead of node.busyPower
            elif _is_fog(node):
                cpu_dur["fog"] += dt




        t0 = self.env.now
        yield self._cpu_exec(client, mips=1000)
        _cpu = self.env.now - t0
        self.timekeeper.record_tuple_cpu("SENSOR", _cpu)
        _classify_cpu(client, _cpu)

        # client -> m1 (UPLOAD)
        t_net = self.env.now
        yield self._send_over_network(client, m1, bytes_size=500)
        d = self.env.now - t_net
        net_dur["all"] += d
        net_dur["up"]  += d

        # m1 compute
        t1 = self.env.now
        yield self._cpu_exec(m1, mips=2000, fraction=fractions["m1"])
        _cpu = self.env.now - t1
        self.timekeeper.record_tuple_cpu("RAW_DATA", _cpu)
        _classify_cpu(m1, _cpu)

        def branch1():
            # m1 -> m2
            t_net = self.env.now
            yield self._send_over_network(m1, m2, bytes_size=500)
            d = self.env.now - t_net
            net_dur["all"] += d
            # fog compute (m2)
            t2 = self.env.now
            yield self._cpu_exec(m2, mips=2500, fraction=fractions["m2"])
            _cpu = self.env.now - t2
            self.timekeeper.record_tuple_cpu("FILTERED_DATA1", _cpu)
            _classify_cpu(m2, _cpu)
            # m2 -> client (download; you can ignore for paper or still count in "all")
            t_net = self.env.now
            yield self._send_over_network(m2, client, bytes_size=500)
            net_dur["all"] += self.env.now - t_net

        def branch2():
            # m1 -> m3
            t_net = self.env.now
            yield self._send_over_network(m1, m3, bytes_size=500)
            d = self.env.now - t_net
            net_dur["all"] += d
            # fog/cloud compute (m3)
            t3 = self.env.now
            yield self._cpu_exec(m3, mips=4000, fraction=fractions["m3"])
            _cpu = self.env.now - t3
            self.timekeeper.record_tuple_cpu("FILTERED_DATA2", _cpu)
            _classify_cpu(m3, _cpu)
            # m3 -> client (download)
            t_net = self.env.now
            yield self._send_over_network(m3, client, bytes_size=500)
            net_dur["all"] += self.env.now - t_net

        p1 = self.env.process(branch1())
        p2 = self.env.process(branch2())
        yield self.env.all_of([p1, p2])

        t4a = self.env.now
        yield self._cpu_exec(client, mips=14)          # from Java model
        self.timekeeper.record_tuple_cpu("RESULT1", self.env.now - t4a)

        # RESULT2 display
        t4b = self.env.now
        yield self._cpu_exec(client, mips=28)          # from Java model
        self.timekeeper.record_tuple_cpu("RESULT2", self.env.now - t4b)

        self.sink.record_loop_latency(start, self.env.now)

        total_latency = self.env.now - start
        if hasattr(self.place, 'update'):
            reward_payload = {
                "total_latency": total_latency,
                "t_up": net_dur["up"],
                "t_fog_proc": cpu_dur["fog"],
                # optional if you later model cloud fixed transmission time:
                "t_fix": 0.0,
                "energy": energy
            }
            self.place.update(mobile_id, reward_payload)

        