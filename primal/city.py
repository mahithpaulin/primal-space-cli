import json
import os
import sys
import time
from pathlib import Path

from .api import ApiClient, ApiError
from .config import load_config

DEFAULT_ADMIN_KEY_FILES = (
    Path.home() / ".config" / "primal" / "admin.key",
    Path.home() / ".primal" / "admin.key",
)


def find_admin_key(config=None):
    config = config or load_config()
    candidates = [
        config.get("admin_key"),
        os.environ.get("PRIMAL_ADMIN_KEY"),
    ]
    for path in DEFAULT_ADMIN_KEY_FILES:
        try:
            candidates.append(path.read_text(encoding="utf-8"))
        except OSError:
            continue
    for candidate in candidates:
        if candidate and str(candidate).strip():
            return str(candidate).strip()
    return None


def client_for(config):
    return ApiClient(config["server_url"], token=config.get("token"), timeout=config.get("request_timeout", 20))


def print_charter(charter):
    print(f"PrimalSpace charter · version {charter.get('version')} · hash {str(charter.get('hash'))[:12]}")
    for section in charter.get("sections", []):
        print(f"\n{section.get('title')}")
        print(f"  {section.get('body')}")


def print_citizenship(citizenship):
    print(f"State: {citizenship.get('state')}")
    print(f"Address: {citizenship.get('address') or 'not issued yet'}")
    print(f"Compute units: {citizenship.get('compute_units') or 0} · RAM {citizenship.get('ram_mb') or 0} MB · {citizenship.get('cores') or 0} cores")
    if citizenship.get("terms_version"):
        print(f"Charter accepted: {citizenship.get('terms_version')} at {citizenship.get('accepted_at')}")
    if citizenship.get("reasons"):
        print(f"Open issues: {', '.join(citizenship.get('reasons'))}")


def apply_citizenship(config, accept=False):
    client = client_for(config)
    charter = client.charter()
    print_charter(charter)
    if not accept:
        print("\nRe-run with --yes to accept these terms and apply for citizenship.")
        return 1
    payload = client.apply_citizenship(config["device_id"], charter.get("version"), True)
    print("\nApplication submitted.")
    print_citizenship(payload.get("citizenship") or {})
    return 0


def city_request(config, text, kind="auto", mode="fanout", device_id=None, wait=True):
    admin_key = find_admin_key(config)
    if not admin_key:
        raise RuntimeError("admin key not found; set PRIMAL_ADMIN_KEY or place it in ~/.config/primal/admin.key")
    client = client_for(config)
    payload = client.city_request(text, kind=kind, mode=mode, device_id=device_id, admin_key=admin_key)
    request = payload.get("request") or {}
    print(f"Core request: {request.get('kind')} · fingerprint {request.get('fingerprint')}")
    job = payload.get("job")
    if not job:
        task = payload.get("task") or {}
        print(f"Task queued: {task.get('id')} · {task.get('workload')} · {task.get('status')}")
        return 0
    print(f"Job {job.get('id')} · {job.get('shard_count')} shard(s) · {job.get('status')}")
    if not wait:
        return 0
    deadline = time.time() + 180
    while time.time() < deadline:
        status = client.city_job(job["id"], admin_key=admin_key)
        current = status.get("job") or {}
        if current.get("status") in {"completed", "failed", "cancelled"}:
            break
        time.sleep(2)
    for shard in current.get("shards", []):
        output = (shard.get("stdout") or "").strip()
        print(f"\n[{shard.get('index')}] {shard.get('device_name') or 'unassigned'} · {shard.get('status')} · {shard.get('duration_ms')}ms")
        if output:
            print(output)
        elif shard.get("value") is not None:
            print(json.dumps(shard.get("value"), indent=2))
        if shard.get("error"):
            print(f"error: {shard.get('error')}")
    return 0


def city_citizens(config):
    admin_key = find_admin_key(config)
    if not admin_key:
        raise RuntimeError("admin key not found; set PRIMAL_ADMIN_KEY or place it in ~/.config/primal/admin.key")
    client = client_for(config)
    payload = client.city_citizens(admin_key=admin_key)
    citizens = payload.get("citizens") or []
    print(f"{len(citizens)} registered device(s)")
    for citizen in citizens:
        print(
            f"  {citizen.get('address') or 'unassigned'} · {citizen.get('name')} · {citizen.get('state')} · "
            f"units {citizen.get('compute_units') or 0} · balance {citizen.get('balance') or 0:.3f} CU"
        )
    return 0


def city_ledger(config):
    admin_key = find_admin_key(config)
    if not admin_key:
        raise RuntimeError("admin key not found; set PRIMAL_ADMIN_KEY or place it in ~/.config/primal/admin.key")
    client = client_for(config)
    payload = client.city_ledger(admin_key=admin_key)
    treasury = payload.get("treasury") or {}
    print(f"Treasury: presence {treasury.get('presence', 0):.3f} CU · work {treasury.get('work', 0):.3f} CU · spent {treasury.get('spent', 0):.3f} CU")
    print(f"Certified citizens: {treasury.get('citizens', 0)} · certified balance {treasury.get('certified_balance', 0):.3f} CU")
    for event in (treasury.get("events") or [])[:10]:
        print(f"  {event.get('created_at')} · {event.get('address') or event.get('device_id')} · {event.get('kind')} · {event.get('amount')}")
    return 0


def city_benefits(config, redeem=None):
    client = client_for(config)
    payload = client.benefits(device_id=config.get("device_id"))
    benefits = payload.get("benefits") or []
    citizens = payload.get("citizens") or []
    redeemed = payload.get("redeemed") or []
    balance = payload.get("balance") or 0
    if redeem:
        target = config.get("device_id")
        try:
            client.redeem_benefit(target, redeem)
        except ApiError as error:
            if error.message == "insufficient_balance":
                print(f"Not enough CU for {redeem}. Keep the node online and lending to earn more.")
            else:
                print(f"Redeem failed: {error.message}")
            return 1
        print(f"Redeemed {redeem}")
        payload = client.benefits(device_id=config.get("device_id"))
        redeemed = payload.get("redeemed") or []
        balance = payload.get("balance") or 0
        print(f"Balance: {balance:.3f} CU")
        return 0
    if citizens:
        print(f"{len(citizens)} certified citizen(s)")
        for citizen in citizens:
            owned = ", ".join(item.get("label", item.get("id")) for item in citizen.get("redeemed") or [])
            print(f"  {citizen.get('address') or 'unassigned'} · {citizen.get('name')} · {float(citizen.get('balance') or 0):.3f} CU")
            if owned:
                print(f"    perks: {owned}")
    else:
        print(f"Your balance: {float(balance):.3f} CU")
        for item in redeemed:
            print(f"  owned: {item.get('label', item.get('id'))}")
    print("\nPerks catalogue:")
    for benefit in benefits:
        print(f"  {benefit.get('id')} · {benefit.get('label')} · {benefit.get('cost')} CU · {benefit.get('description')}")
    return 0


def city_districts(config, action=None, name=None, district_id=None, post_title=None, post_body=None, body=None):
    client = client_for(config)
    if action and action != "list":
        payload = {
            "action": action,
            "device_id": config.get("device_id"),
            "district_id": district_id,
            "name": name,
            "title": post_title,
            "body": post_body or body,
        }
        result = client.district_action(payload)
        if action == "create" and result.get("district"):
            print(f"Founded district {result['district'].get('name')} ({result['district'].get('id')})")
        elif action == "join" and result.get("district"):
            print(f"Joined {result['district'].get('name')}")
        elif action == "leave" and result.get("district"):
            print(f"Left {result['district'].get('name')}")
        elif result.get("post"):
            print(f"Posted: {result['post'].get('title')}")
        return 0
    payload = client.districts(device_id=config.get("device_id"))
    districts = payload.get("districts") or []
    if not districts:
        print("No districts yet. Found one: primal city district create --name Builders")
        return 0
    for district in districts:
        print(f"{district.get('name')} · {district.get('kind')} · {district.get('member_count')} member(s) · {district.get('post_count')} post(s)")
        if district.get('description'):
            print(f"  {district['description']}")
    return 0


def city_neighbourhood(config, limit=30):
    client = client_for(config)
    payload = client.neighbourhood(device_id=config.get("device_id"), limit=limit)
    citizens = payload.get("citizens") or []
    print(f"Neighbourhood · {len(citizens)} citizen(s) by connection")
    for index, citizen in enumerate(citizens, start=1):
        districts = ", ".join(item.get("name", "") for item in citizen.get("districts") or [])
        print(
            f"  {index:02d} {citizen.get('address') or 'unassigned'} · {citizen.get('name')} · "
            f"{citizen.get('connections')} connection(s) · {float(citizen.get('balance') or 0):.3f} CU"
            + (f" · {districts}" if districts else "")
        )
    return 0
