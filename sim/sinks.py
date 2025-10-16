class DisplaySink:
    def __init__(self, timekeeper, loop_name="loop1"):
        self.timekeeper = timekeeper
        self.loop_name = loop_name

    def record_loop_latency(self, start_t: float, end_t: float):
        self.timekeeper.record_loop(self.loop_name, end_t - start_t)
