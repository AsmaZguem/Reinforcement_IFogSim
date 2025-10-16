from dataclasses import dataclass

@dataclass
class DeviceSpec:
    mips: float
    busyPower: float
    idlePower: float
    upBwMbps: float
    downBwMbps: float

@dataclass
class TopologyConfig:
    device_types: dict

    @staticmethod
    def from_dict(d: dict) -> "TopologyConfig":
        devs = {}
        for k, v in d.get("device_types", {}).items():
            devs[k] = DeviceSpec(
                mips=float(v["mips"]),
                busyPower=float(v["busyPower"]),
                idlePower=float(v["idlePower"]),
                upBwMbps=float(v.get("upBwMbps",10000.0)),
                downBwMbps=float(v.get("downBwMbps",10000.0)),
            )
        return TopologyConfig(device_types=devs)
