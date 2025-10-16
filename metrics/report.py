from sim.trace import line

def print_report(time_summary: dict, nodes: list):
    print("\n=== Résumé latences (s) par loop ===")
    for loop, s in time_summary.items():
        print(f"{loop:12s}  count={s['count']:4d}  avg={s['avg_s']:.6f}  p95={s['p95_s']:.6f}")

    print("\n=== Énergie par nœud ===")
    for n in nodes:
        if hasattr(n, "finalize"):
            n.finalize()
        wh = n.energy.energy_j / 3600.0
        print(f"{n.name:12s}  Wh={wh:.6f}")

def print_java_footer(env_now_s: float, timekeeper, nodes, cloud_node,
                      migration_time_s: float, network_usage: float, cloud_cost: float):
    line("=========================================")
    line("============== RESULTS ==================")
    line("=========================================")
    line(f"EXECUTION TIME : {int(env_now_s)}")
    line("=========================================")
    line("APPLICATION LOOP DELAYS")
    line("=========================================")
    s = timekeeper.summary().get("loop1", None)
    if s:
        line("[SENSOR, clientModule, mService1, mService2, mService3, DISPLAY] ---> {}".format(s["avg_s"]))
    line("=========================================")
    line("TUPLE CPU EXECUTION DELAY")
    line("=========================================")
    for k, v in timekeeper.tuple_cpu_summary().items():
        line(f"{k} ---> {v}")
    line("=========================================")
    for n in nodes:
        n.finalize()
        e = n.energy.energy_j
        line(f"{n.name} : Energy Consumed = {e}")
    line(f"\nCost of execution in cloud = {cloud_cost}")
    line(f"Total network usage = {network_usage:.2f}")
    line(f"Total time required for module migration = {migration_time_s}")