import json
import urllib.error
import urllib.parse
import urllib.request

from . import __version__

_UNSET = object()


class ApiError(Exception):
    def __init__(self, status, message, payload=None):
        super().__init__(message)
        self.status = status
        self.message = message
        self.payload = payload


class ApiClient:
    def __init__(self, server_url, token=None, timeout=20):
        self.server_url = server_url.rstrip("/")
        self.token = token
        self.timeout = timeout

    def request(self, method, path, payload=None, token=_UNSET, admin_key=None, timeout=None):
        url = f"{self.server_url}{path}"
        data = None
        headers = {
            "Accept": "application/json",
            "User-Agent": f"primal-cli/{__version__}",
        }
        if payload is not None:
            data = json.dumps(payload).encode("utf-8")
            headers["Content-Type"] = "application/json"
        auth_token = self.token if token is _UNSET else token
        if auth_token:
            headers["Authorization"] = f"Bearer {auth_token}"
        if admin_key:
            headers["X-Primal-Admin-Key"] = admin_key

        request = urllib.request.Request(url, data=data, headers=headers, method=method)
        try:
            with urllib.request.urlopen(request, timeout=timeout or self.timeout) as response:
                body = response.read()
        except urllib.error.HTTPError as error:
            body = error.read()
            try:
                parsed = json.loads(body.decode("utf-8"))
            except (UnicodeDecodeError, json.JSONDecodeError):
                parsed = {}
            message = parsed.get("error") or f"HTTP {error.code}"
            raise ApiError(error.code, message, parsed) from error
        except urllib.error.URLError as error:
            raise ApiError(None, f"network error: {error.reason}") from error
        except TimeoutError as error:
            raise ApiError(None, "request timed out") from error

        if not body:
            return {}
        try:
            return json.loads(body.decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError) as error:
            raise ApiError(None, "invalid JSON from server") from error

    def register(self, enrollment_key, install_id, device):
        return self.request(
            "POST",
            "/api/v1/register",
            {
                "enrollment_key": enrollment_key,
                "install_id": install_id,
                "device": device,
            },
            token=None,
        )

    def heartbeat(
        self,
        device_id,
        metrics,
        worker,
        cli_version,
        workloads=None,
        credits=None,
        lending=None,
        profile=None,
        wallet=None,
        caps=None,
        agent=None,
        terminal=None,
    ):
        payload = {
            "device_id": device_id,
            "metrics": metrics,
            "worker": worker,
            "cli_version": cli_version,
        }
        if workloads:
            payload["workloads"] = workloads
        if credits:
            payload["credits"] = credits
        if lending:
            payload["lending"] = lending
        if profile:
            payload["profile"] = profile
        if wallet:
            payload["wallet"] = wallet
        if caps:
            payload["caps"] = caps
        if agent:
            payload["agent"] = agent
        if terminal:
            payload["terminal"] = terminal
        return self.request("POST", "/api/v1/heartbeat", payload)

    def disconnect(self, device_id):
        return self.request("POST", "/api/v1/disconnect", {"device_id": device_id})

    def terminal_commands(self, device_id):
        return self.request(
            "GET",
            f"/api/v1/terminal/commands?device_id={urllib.parse.quote(device_id)}",
        )

    def terminal_result(self, device_id, command_id, status="completed", output="", exit_code=None, error=None):
        payload = {
            "device_id": device_id,
            "command_id": command_id,
            "status": status,
            "output": output,
            "exit_code": exit_code,
        }
        if error:
            payload["error"] = error
        return self.request("POST", "/api/v1/terminal/result", payload)

    def charter(self):
        return self.request("GET", "/api/v1/charter", token=None)

    def citizenship(self, device_id):
        return self.request(
            "GET",
            f"/api/v1/citizenship?device_id={urllib.parse.quote(device_id)}",
        )

    def apply_citizenship(self, device_id, terms_version=None, accepted=True):
        payload = {"device_id": device_id, "accepted": accepted}
        if terms_version:
            payload["terms_version"] = terms_version
        return self.request("POST", "/api/v1/citizenship", payload)

    def city_request(self, input_text, kind="auto", mode="fanout", device_id=None, admin_key=None):
        payload = {"input": input_text, "kind": kind, "mode": mode}
        if device_id:
            payload["device_id"] = device_id
        return self.request("POST", "/api/v1/city/request", payload, admin_key=admin_key)

    def city_job(self, job_id, admin_key=None):
        return self.request(
            "GET",
            f"/api/v1/core/run?job_id={urllib.parse.quote(job_id)}",
            admin_key=admin_key,
        )

    def city_citizens(self, admin_key=None):
        return self.request("GET", "/api/v1/city/request?view=citizens", admin_key=admin_key)

    def city_ledger(self, admin_key=None):
        return self.request("GET", "/api/v1/treasury", admin_key=admin_key)

    def get_devices(self):
        return self.request("GET", "/api/v1/devices", token=None)

    def get_device(self, device_id):
        return self.request("GET", f"/api/v1/devices/{device_id}")

    def claim(self, device_id, compute_enabled, workloads=None):
        payload = {"device_id": device_id, "compute_enabled": compute_enabled}
        if workloads:
            payload["workloads"] = list(workloads)
        return self.request(
            "POST",
            "/api/v1/tasks/claim",
            payload,
        )

    def get_task(self, device_id, task_id):
        return self.request(
            "GET",
            f"/api/v1/tasks/{task_id}?device_id={urllib.parse.quote(device_id)}",
        )

    def mark_executing(self, device_id, task_id):
        return self.request(
            "POST",
            "/api/v1/tasks/executing",
            {"device_id": device_id, "task_id": task_id},
        )

    def get_history(self, device_id, limit=50):
        query = f"?device_id={urllib.parse.quote(device_id)}&limit={int(limit)}"
        return self.request("GET", f"/api/v1/history{query}")

    def submit_result(
        self,
        device_id,
        task_id,
        status,
        result=None,
        duration_ms=None,
        error=None,
        metrics=None,
        stdout=None,
    ):
        payload = {
            "device_id": device_id,
            "task_id": task_id,
            "status": status,
            "duration_ms": duration_ms,
            "error": error,
            "metrics": metrics,
        }
        if result is not None:
            payload["result"] = result
        if stdout is not None:
            payload["stdout"] = stdout
        return self.request("POST", "/api/v1/tasks/result", payload)

    def get_peers(self, device_id):
        return self.request("GET", f"/api/v1/peers?device_id={urllib.parse.quote(device_id)}")

    def get_groups(self, device_id):
        return self.request("GET", f"/api/v1/groups?device_id={urllib.parse.quote(device_id)}")

    def create_group(self, device_id, name, members):
        return self.request(
            "POST",
            "/api/v1/groups",
            {"device_id": device_id, "name": name, "members": list(members or [])},
        )

    def get_messages(self, device_id, since=None):
        query = f"?device_id={urllib.parse.quote(device_id)}"
        if since:
            query += f"&since={urllib.parse.quote(since)}"
        return self.request("GET", f"/api/v1/messages{query}")

    def send_message(self, device_id, to, body, topic="chat"):
        return self.request(
            "POST",
            "/api/v1/messages",
            {"device_id": device_id, "to": to, "body": body, "topic": topic},
        )

    def create_task(self, device_id, workload, params, resource_limits, admin_key):
        return self.request(
            "POST",
            "/api/v1/tasks",
            {
                "device_id": device_id,
                "workload": workload,
                "params": params,
                "resource_limits": resource_limits,
            },
            token=None,
            admin_key=admin_key,
        )

    def cancel_task(self, task_id, admin_key):
        return self.request(
            "POST",
            f"/api/v1/tasks/{task_id}",
            {},
            token=None,
            admin_key=admin_key,
        )


    def benefits(self, device_id=None, admin_key=None):
        query = f"?device_id={device_id}" if device_id else ""
        return self.request("GET", f"/api/v1/benefits{query}", admin_key=admin_key)

    def redeem_benefit(self, device_id, benefit_id, admin_key=None):
        return self.request(
            "POST",
            "/api/v1/benefits",
            {"device_id": device_id, "benefit_id": benefit_id},
            admin_key=admin_key,
        )

    def districts(self, device_id=None, district_id=None, admin_key=None):
        params = []
        if device_id:
            params.append(f"device_id={device_id}")
        if district_id:
            params.append(f"district_id={district_id}")
        query = f"?{'&'.join(params)}" if params else ""
        return self.request("GET", f"/api/v1/districts{query}", admin_key=admin_key)

    def district_action(self, payload, admin_key=None):
        return self.request("POST", "/api/v1/districts", payload, admin_key=admin_key)

    def neighbourhood(self, device_id=None, limit=30, admin_key=None):
        params = []
        if device_id:
            params.append(f"device_id={device_id}")
        params.append(f"limit={limit}")
        return self.request("GET", f"/api/v1/neighbourhood?{'&'.join(params)}", admin_key=admin_key)
