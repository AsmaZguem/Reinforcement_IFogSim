import simpy
import inspect
from config_loader import load_app_config, load_topology_config
from metrics.timekeeper import TimeKeeper
from metrics.report import print_report, print_java_footer
from sim.sinks import DisplaySink
from sim.sources import SensorSource
from sim.pipeline import Pipeline
from placement.broker import Broker
from topology.mobility import MobilityManager
from topology.runtime import NodeRuntime
from sim.trace import line
from sim.network import get_network_usage  # Import the new function
from placement.a2c import A2CPlacement
from simpy.events import AllOf

def dump_obj(obj, title="Object dump", max_len=300):
    print(f"\n=== {title} ({type(obj).__name__}) ===")
    items = []
    if hasattr(obj, "__dict__"):
        items.extend(sorted(obj.__dict__.items()))
    else:
        for name in sorted(dir(obj)):
            if name.startswith("_"):
                continue
            try:
                value = getattr(obj, name)
            except Exception as e:
                items.append((name, f"<error: {e}>"))
            else:
                if not (inspect.isroutine(value) or inspect.isclass(value) or inspect.ismodule(value)):
                    items.append((name, value))
    for k, v in items:
        try:
            s = repr(v)
        except Exception as e:
            s = f"<repr failed: {e}>"
        if len(s) > max_len:
            s = s[:max_len] + "…"
        print(f"- {k}: {type(v).__name__} = {s}")


def _module_size_units_from_cfg(app_cfg, names=("mService1", "mService2"), fallback=400):
    total = 0
    for n in names:
        try:
            total += int(getattr(app_cfg.modules[n], "size"))
        except Exception:
            pass
    return total or fallback


def main():
    line("Starting Cardiovascular Health Monitoring Application...")
    env = simpy.Environment()
    app_cfg = load_app_config("config/app.json")
    topo_cfg = load_topology_config("config/topology.json")

    tk = TimeKeeper()
    sink = DisplaySink(tk, loop_name="loop1")

    broker = Broker(env, app_cfg, topo_cfg, cloud_mode=False)
    broker.build_topology(locator_dir="data")
    for name, node in broker.nodes.items():
        parent_name = node.parent.name if node.parent else "None"
        #print(f"Node {name} -> Parent {parent_name}, Children: {[c.name for c in node.children]}")

    broker.cloud_cost = 0.0
    broker.rate_per_mips = 0.01  # match Java cloud ratePerMips

    # Create mobiles
    n = app_cfg.number_of_mobile_users
    mb_spec = topo_cfg.device_types["mobile"]
    broker.mobiles = []
    broker.gw_by_mobile = {}
    for mid in range(n):
        g = broker.gateways[mid % len(broker.gateways)]
        m = NodeRuntime(env, f"mobile_{mid}", mb_spec.mips, mb_spec.busyPower, mb_spec.idlePower)
        m.up_bw_mbps = mb_spec.upBwMbps
        m.down_bw_mbps = mb_spec.downBwMbps
        m.uplink_latency_ms = 2.0
        m.attach_to(g)
        broker.nodes[m.name] = m
        broker.mobiles.append(m)
        broker.gw_by_mobile[mid] = g
        line(f"Child {m.name}\t----->\tParent {g.name}")

    placement = A2CPlacement(
        cloud_node=broker.cloud,
        gateway_by_mobile=broker.gw_by_mobile,
        cloud_mode=False,
        env=env,
        mobiles=broker.mobiles      
    ) 
    pipe = Pipeline(env, app_cfg, topo_cfg, placement, sink)

    # === mobility setup (Java-compatible accounting) ===
    module_size_units = _module_size_units_from_cfg(app_cfg, ("mService1", "mService2"), fallback=400)
    mm = MobilityManager(env, data_dir="data", module_size_units=module_size_units)
    mm.load_random_paths(number_of_mobiles=n, broker=broker)   # pass broker so lat/lon -> gateway works
    mm.schedule(broker, cluster_latency_ms=2.0)
    sensors_per_mobile = getattr(app_cfg, "sensors_per_mobile", 1)
    period = float(app_cfg.sensor_transmission_time_sec)
    default_count = max(1, int(250.0 // period))
    emissions_per_sensor = getattr(app_cfg, "sensor_transmission_count", default_count)

    done_events = []
    def make_send_fn(mid: int):
        def send_fn(trace_id: str):
            mobile_node = broker.mobiles[mid]
            return pipe.run_sensor_chain(trace_id, mobile_id=mid, mobile_node=mobile_node)
        return send_fn

    for mid in range(n):
        for sid in range(sensors_per_mobile):
            done = env.event()
            # petit décalage pour ne pas tout aligner exactement à t=0
            start_offset = sid * 0.1
            src = SensorSource(
                env,
                period_s=period,
                app_id=app_cfg.app_id,
                mobile_id=mid,
                send_fn=make_send_fn(mid),
                timekeeper=tk,
                max_loops=emissions_per_sensor,
                start_at=start_offset,
                done_event=done,
            )
            env.process(src.run())
            done_events.append(done)

    # --- exécution : jusqu'à ce que tous les capteurs aient fini ---
    env.run(until=AllOf(env, done_events))

    print("-------------------------------------------------------------")
    # si MobilityManager expose migration_count
    if hasattr(mm, "migration_count"):
        print(f"Total migrations: {mm.migration_count}")
    print("-------------------------------------------------------------")

    nodes = [broker.cloud] + broker.proxies + broker.gateways + broker.mobiles
    print_report(tk.summary(), nodes)

    dump_obj(broker, title="Broker fields")
    network_usage = get_network_usage()
    mig_time = getattr(broker, "migration_time_acc", 0.0)


    for node in [broker.cloud] + broker.proxies + broker.gateways + broker.mobiles:
        if hasattr(node, "finalize"):
            node.finalize()


    cloud_cost = broker.cloud_cost

    print(f"Debug: migration_time_acc before footer = {mig_time}")
    print_java_footer(env.now, tk, nodes, broker.cloud, mig_time, network_usage, cloud_cost)


if __name__ == "__main__":

    main()
