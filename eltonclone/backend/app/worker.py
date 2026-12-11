"""Worker process: executes queued runs and fires schedules.

    python -m app.worker                 # WORKER_CONCURRENCY runs at once + the scheduler
    python -m app.worker --no-scheduler  # extra workers on other machines (run the scheduler in one place only)

Stop it with Ctrl+C: runs in progress are finished first unless it is killed, in which case they are failed
(and retried) once their heartbeat times out.
"""
import argparse
import os
import signal
import socket
import threading
import time
import traceback

from . import config, jobs, runner
from .db import IS_SQLITE, engine, migrate

POLL_SECONDS = 2
SCHEDULER_SECONDS = 20
HEARTBEAT_SECONDS = 30


class Worker:
    def __init__(self, concurrency: int, scheduler: bool):
        self.id = f"{socket.gethostname()}:{os.getpid()}"
        self.concurrency, self.scheduler = concurrency, scheduler
        self.stopping = threading.Event()
        self.running: dict[int, str] = {}  # run id -> thread name
        self._lock = threading.Lock()

    def slot(self, n: int):
        name = f"slot-{n}"
        while not self.stopping.is_set():
            try:
                run_id = jobs.claim(self.id)
            except Exception:
                traceback.print_exc()
                run_id = None
            if run_id is None:
                self.stopping.wait(POLL_SECONDS)
                continue
            with self._lock:
                self.running[run_id] = name
            print(f"[{name}] run {run_id} started", flush=True)
            try:
                runner.execute(run_id)
            except Exception:
                traceback.print_exc()
            finally:
                with self._lock:
                    self.running.pop(run_id, None)
            print(f"[{name}] run {run_id} finished", flush=True)

    def housekeeping(self):
        """Heartbeat for our runs, recover lost runs, fire schedules."""
        last_beat = last_tick = 0.0
        while not self.stopping.is_set():
            now = time.monotonic()
            try:
                if now - last_beat >= HEARTBEAT_SECONDS:
                    with self._lock:
                        ids = list(self.running)
                    jobs.heartbeat(ids)
                    last_beat = now
                if self.scheduler and now - last_tick >= SCHEDULER_SECONDS:
                    jobs.reap_lost_runs()
                    for run_id in jobs.schedule_tick(preflight=runner.preflight):
                        print(f"[scheduler] queued run {run_id}", flush=True)
                    last_tick = now
            except Exception:
                traceback.print_exc()
            self.stopping.wait(2)

    def serve(self):
        migrate()
        if self.scheduler and not _single_scheduler():
            print("Another scheduler holds the lock: running without the scheduler", flush=True)
            self.scheduler = False
        threads = [threading.Thread(target=self.slot, args=(i,), name=f"slot-{i}", daemon=True) for i in range(self.concurrency)]
        threads.append(threading.Thread(target=self.housekeeping, name="housekeeping", daemon=True))
        for t in threads:
            t.start()
        print(f"Worker {self.id}: {self.concurrency} slots, scheduler {'on' if self.scheduler else 'off'}, "
              f"db {'SQLite' if IS_SQLITE else engine.dialect.name}", flush=True)

        def stop(*_):
            print("Stopping: finishing the runs in progress (Ctrl+C again to force)", flush=True)
            if self.stopping.is_set():
                os._exit(1)
            self.stopping.set()
        signal.signal(signal.SIGINT, stop)
        signal.signal(signal.SIGTERM, stop)
        while any(t.is_alive() for t in threads):
            time.sleep(0.5)


_scheduler_conn = None


def _single_scheduler() -> bool:
    """On PostgreSQL only one process may schedule (session advisory lock); SQLite setups run one worker."""
    global _scheduler_conn
    if IS_SQLITE:
        return True
    from sqlalchemy import text
    _scheduler_conn = engine.connect()
    return bool(_scheduler_conn.execute(text("SELECT pg_try_advisory_lock(424242)")).scalar())


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--concurrency", type=int, default=config.WORKER_CONCURRENCY)
    ap.add_argument("--no-scheduler", action="store_true")
    args = ap.parse_args()
    Worker(args.concurrency, not args.no_scheduler).serve()


if __name__ == "__main__":
    main()
