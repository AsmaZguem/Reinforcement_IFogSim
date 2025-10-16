class EdgewardPlacement:
    def __init__(self, cloud_node, gateway_by_mobile: dict, cloud_mode=False):
        self.cloud = cloud_node
        self.gw_by_mobile = gateway_by_mobile
        self.cloud_mode = cloud_mode

    def place_for_mobile(self, mobile_id: int):
        gw = self.gw_by_mobile[mobile_id]
        if self.cloud_mode:
            return {"client": "mobile", "m1": self.cloud, "m2": self.cloud, "m3": self.cloud, "gw": gw}
        return {"client": "mobile", "m1": gw, "m2": gw, "m3": self.cloud, "gw": gw}
