from typing import Optional, Any, Tuple, List
import simpy

Hop = Tuple[Any, Any]

def bw_Bps(mbps: float) -> float:
    try: return float(mbps) * 1_000_000.0 / 8.0
    except: return 1.0

def _hop_propagation_seconds(u, v) -> float:
    if v == u.parent:  # Upstream
        return float(u.uplink_latency_ms) / 1000.0
    else:  # Downstream (assume v is child)
        return float(v.uplink_latency_ms) / 1000.0

def _hop_bandwidth_Bps(u, v) -> float:
    if v == u.parent:  # Upstream
        mbps = getattr(u, "up_bw_mbps", 10_000.0)
    else:  # Downstream
        mbps = getattr(u, "down_bw_mbps", 10_000.0)
    return max(bw_Bps(mbps), 1.0)
NETWORK_USAGE = 0.0
def transmit(env: simpy.Environment, path_hops: List[Hop], bytes_size: int, link_latencies_ms: Optional[dict] = None):
    global NETWORK_USAGE
    total = 0.0
    size = float(bytes_size)
    #print(f"Transmitting {size} bytes over hops: {[(u.name, v.name) for u, v in path_hops]}")  # Debug print
    for (u, v) in path_hops:
        prop = _hop_propagation_seconds(u, v)
        bw = _hop_bandwidth_Bps(u, v)
        tx = size / bw
        latency = prop + tx
        total += latency
        NETWORK_USAGE += latency * size  # Match iFogSim's weighted usage
        #print(f"Hop {u.name} -> {v.name}: latency={latency:.6f}s, contribution={latency * size:.2f}, networkusage ={NETWORK_USAGE:.2f}")  # Debug prin
    yield env.timeout(total)



def get_network_usage() -> float:
    global NETWORK_USAGE
    return NETWORK_USAGE