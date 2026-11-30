"""Stable subscription identities for the PC world-state categories."""

import hashlib
import json


def _fields(row, *names):
    return {key: row[key] for key in names if row.get(key) is not None}


def _identity(row):
    if not isinstance(row, dict):
        raise ValueError("Invalid rotation record")
    key = row.get("id") or _fields(row, "activation", "expiry", "node", "name", "title", "description")
    if not key:
        raise ValueError("Missing rotation identity")
    return json.dumps(key, sort_keys=True, ensure_ascii=False)


def _members(rows, inactive=None):
    if not isinstance(rows, list):
        raise ValueError("Invalid rotation list")
    return sorted({_identity(row) for row in rows if not (
        isinstance(row, dict) and inactive and row.get(inactive) is True
    )})


def rotation_fingerprint(endpoint, payload):
    if endpoint in {"alerts", "events", "invasions"}:
        inactive = "completed" if endpoint == "invasions" else "expired"
        state = _members(payload, inactive)
    elif not isinstance(payload, dict):
        raise ValueError("Invalid rotation object")
    elif endpoint.endswith("Cycle"):
        state = payload.get("state") or _fields(payload, "isDay", "isWarm", "active")
    elif endpoint == "voidTrader":
        state = _fields(payload, "active") if isinstance(payload.get("active"), bool) else None
    elif endpoint == "steelPath":
        reward = payload.get("currentReward")
        state = _fields(reward, "name", "asString", "cost") if isinstance(reward, dict) else None
    elif endpoint == "nightwave":
        challenges = payload.get("activeChallenges", payload.get("challenges"))
        state = _fields(payload, "season", "phase", "tag")
        if challenges is not None:
            state["challenges"] = _members(challenges)
    elif endpoint in {"sortie", "archonHunt", "arbitration"}:
        state = _fields(payload, "boss", "node", "type", "enemy")
        for field in ("id", "activation", "expiry"):
            if payload.get(field):
                state[field] = payload[field]
                break
        missions = payload.get("variants") or payload.get("missions")
        if isinstance(missions, list):
            state["missions"] = [
                _fields(row, "node", "type", "missionType", "modifier") for row in missions
                if isinstance(row, dict)
            ]
    else:
        raise ValueError("Unknown rotation category")
    if not state and not isinstance(state, list):
        raise ValueError("Missing rotation state")
    encoded = json.dumps(state, sort_keys=True, ensure_ascii=False).encode("utf-8")
    return hashlib.sha256(encoded).hexdigest()
