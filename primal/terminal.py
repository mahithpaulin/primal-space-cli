import os
import platform
import subprocess
import threading
import time
from pathlib import Path

from .api import ApiClient, ApiError
from .config import load_config

MAX_OUTPUT = 30000
POLL_SECONDS = 3
DEFAULT_TIMEOUT = 60


def terminal_payload(config):
    if not config.get("terminal_enabled"):
        return {"enabled": False}
    shell = os.environ.get("SHELL") or ("cmd.exe" if os.name == "nt" else "/bin/sh")
    return {
        "enabled": True,
        "shell": Path(shell).name[:64],
        "host": platform.node()[:64],
    }


def safe_environment():
    env = {}
    for key, value in os.environ.items():
        if key.startswith("PRIMAL_"):
            continue
        env[key] = value
    return env


def run_command(command, timeout=DEFAULT_TIMEOUT):
    shell = os.environ.get("SHELL") or ("cmd.exe" if os.name == "nt" else "/bin/sh")
    options = {}
    if os.name != "nt":
        options["executable"] = shell
    started = time.time()
    try:
        result = subprocess.run(
            command,
            shell=True,
            cwd=str(Path.home()),
            capture_output=True,
            text=True,
            errors="replace",
            timeout=max(1, min(int(timeout), 300)),
            env=safe_environment(),
            **options,
        )
    except subprocess.TimeoutExpired:
        return {
            "status": "failed",
            "output": "",
            "exit_code": None,
            "error": "terminal_timeout",
            "duration_ms": int((time.time() - started) * 1000),
        }
    except OSError as error:
        return {
            "status": "failed",
            "output": "",
            "exit_code": None,
            "error": str(error)[:200],
            "duration_ms": int((time.time() - started) * 1000),
        }
    output = result.stdout or ""
    if result.stderr:
        output = f"{output}\n[stderr]\n{result.stderr}" if output else result.stderr
    return {
        "status": "completed" if result.returncode == 0 else "failed",
        "output": output[:MAX_OUTPUT],
        "exit_code": result.returncode,
        "error": None if result.returncode == 0 else f"exit {result.returncode}",
        "duration_ms": int((time.time() - started) * 1000),
    }


def run_pending(config, log=None):
    device_id = config.get("device_id")
    token = config.get("token")
    if not device_id or not token:
        return 0
    client = ApiClient(config["server_url"], token=token, timeout=config.get("request_timeout", 20))
    payload = client.terminal_commands(device_id)
    commands = payload.get("commands") or []
    for command in commands:
        command_id = command.get("id")
        text = command.get("command") or ""
        if not command_id or not text:
            continue
        if log:
            log.info("terminal: running %s", text[:120])
        result = run_command(text, timeout=command.get("timeout") or DEFAULT_TIMEOUT)
        try:
            client.terminal_result(
                device_id,
                command_id,
                status=result["status"],
                output=result["output"],
                exit_code=result["exit_code"],
                error=result["error"],
            )
        except (ApiError, OSError) as error:
            if log:
                log.warning("terminal: result upload failed: %s", error)
        if log:
            log.info(
                "terminal: %s in %sms",
                result["status"],
                result.get("duration_ms", 0),
            )
    return len(commands)


def run_terminal_loop(stop, log=None):
    while not stop.is_set():
        try:
            config = load_config()
            if config.get("terminal_enabled"):
                run_pending(config, log)
        except (ApiError, OSError, RuntimeError) as error:
            if log:
                log.warning("terminal poll failed: %s", error)
        stop.wait(POLL_SECONDS)


def start_thread(stop, log=None):
    thread = threading.Thread(
        target=run_terminal_loop,
        args=(stop, log),
        name="primal-terminal",
        daemon=True,
    )
    thread.start()
    return thread
