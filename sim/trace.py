VERBOSE = True
LOG_FILE = None

def _out(s: str):
    if LOG_FILE:
        with open(LOG_FILE, "a", encoding="utf-8") as f:
            f.write(s + "\n")
    else:
        print(s)

def line(s: str):
    if VERBOSE: _out(s)

def tline(now: float, s: str):
    if VERBOSE: _out(f"{now:.1f} {s}")
