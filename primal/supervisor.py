import logging
import signal
import threading
import time

from .config import load_config
from .state import log_path, running_pid, start_daemon, write_runtime

LOG = logging.getLogger("primal.supervisor")
STOP = threading.Event()
CHECK_SECONDS = 20


def worker_should_run(config):
    if not config.get("device_id") or not config.get("token"):
        return False
    if config.get("worker_paused"):
        return False
    if config.get("compute_mode") in (None, "", "off"):
        return False
    return bool(config.get("compute_enabled"))


def ensure_daemons():
    config = load_config()
    actions = []
    if not config.get("device_id") or not config.get("token"):
        return actions
    if not running_pid("heartbeat"):
        pid = start_daemon("heartbeat", ["_heartbeat"])
        actions.append(f"heartbeat started (pid {pid})")
    if worker_should_run(config) and not running_pid("worker"):
        pid = start_daemon("worker", ["_worker"])
        actions.append(f"worker started (pid {pid})")
    return actions


def run_supervisor():
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    )

    def handle_signal(_signum, _frame):
        STOP.set()

    signal.signal(signal.SIGTERM, handle_signal)
    signal.signal(signal.SIGINT, handle_signal)

    LOG.info("supervisor starting (log %s)", log_path("supervisor"))
    while not STOP.is_set():
        try:
            for action in ensure_daemons():
                LOG.info("supervisor: %s", action)
        except (OSError, RuntimeError) as error:
            LOG.warning("supervisor check failed: %s", error)
        write_runtime({"supervisor_seen_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())})
        STOP.wait(CHECK_SECONDS)
    LOG.info("supervisor stopped")
