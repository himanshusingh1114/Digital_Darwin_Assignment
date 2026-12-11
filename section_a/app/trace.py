"""One JSONL trace file per case: step, agent, event, tool, args, status, latency_ms."""
import json, time
from pathlib import Path

EVENTS = {"plan", "delegate", "tool_call", "tool_result", "error", "final"}


class Tracer:
    def __init__(self, path: Path):
        path.parent.mkdir(parents=True, exist_ok=True)
        self.f = open(path, "w", encoding="utf-8")
        self.step = 0

    def log(self, agent, event, tool=None, args=None, status="ok", latency_ms=0):
        assert event in EVENTS, event
        self.step += 1
        row = dict(step=self.step, agent=agent, event=event, tool=tool, args=args, status=status, latency_ms=int(latency_ms))
        self.f.write(json.dumps(row, ensure_ascii=False, default=str) + "\n")
        self.f.flush()

    def close(self):
        self.f.close()


class Timer:
    def __enter__(self):
        self.t = time.perf_counter(); return self

    def __exit__(self, *a):
        self.ms = (time.perf_counter() - self.t) * 1000
