import json
from app.models import AppConfig
from topology.models import TopologyConfig

def load_app_config(path: str) -> AppConfig:
    with open(path, encoding="utf-8") as f:
        return AppConfig.from_dict(json.load(f))

def load_topology_config(path: str) -> TopologyConfig:
    with open(path, encoding="utf-8") as f:
        return TopologyConfig.from_dict(json.load(f))
