"""Fissure query and subscription rules share the same canonical topic keys."""

from datetime import datetime, timezone
from typing import Any

from .formatting import MISSION_NAMES


MODES = {
    "normal": ("普通",),
    "steel": ("钢铁", "钢铁之路", "钢径", "sp"),
    "storm": ("九重天", "虚空风暴", "风暴", "railjack"),
}
TIERS = {
    "lith": ("古纪", "t1"),
    "meso": ("前纪", "t2"),
    "neo": ("中纪", "t3"),
    "axi": ("后纪", "t4"),
    "requiem": ("安魂", "t5"),
    "omnia": ("全能", "t6"),
}
MISSIONS = {name.lower().replace(" ", ""): (label, name) for name, label in MISSION_NAMES.items()}
MISSIONS["disruption"] += ("扰敌",)
MISSIONS["extermination"] += ("歼灭战", "exterminate")
GROUPS = (MODES, TIERS, MISSIONS)
LABELS = {key: names[0] for group in GROUPS for key, names in group.items()}
ALIASES = {
    alias.lower().replace(" ", ""): (index, key)
    for index, group in enumerate(GROUPS)
    for key, aliases in group.items()
    for alias in (key, *aliases)
}
LONGEST_FIRST = sorted(ALIASES, key=len, reverse=True)
FILTER_HELP = "可组合一个模式、一个纪元和一种任务，例如：wf 裂隙 钢铁 生存，或 wf 订阅 裂隙 九重天 后纪。"


def fissure_topic(text: str) -> str:
    value = "".join(text.lower().split())
    selected = {}
    while value:
        alias = next((name for name in LONGEST_FIRST if value.startswith(name)), None)
        if not alias:
            raise ValueError(FILTER_HELP)
        index, key = ALIASES[alias]
        if index in selected and selected[index] != key:
            raise ValueError(FILTER_HELP)
        selected[index] = key
        value = value[len(alias):]
    return ":".join(["fissures", *(selected[i] for i in sorted(selected))])


def is_fissure_topic(topic: str) -> bool:
    if topic == "fissures":
        return True
    if not topic.startswith("fissures:"):
        return False
    try:
        return fissure_topic(topic.partition(":")[2].replace(":", " ")) == topic
    except ValueError:
        return False


def filter_label(topic: str) -> str:
    return " ".join(LABELS[key] for key in topic.split(":")[1:])


def _keys(item: dict) -> set[str]:
    keys = set()
    if item.get("isHard") is True:
        keys.add("steel")
    if item.get("isStorm") is True:
        keys.add("storm")
    if not keys:
        keys.add("normal")
    tier_alias = f"t{item.get('tierNum')}"
    if tier_alias in ALIASES:
        keys.add(ALIASES[tier_alias][1])
    for field in ("tier", "missionKey", "missionType"):
        alias = "".join(str(item.get(field, "")).lower().split())
        if field == "missionKey" and alias.startswith("mt_"):
            alias = alias[3:].replace("_", "")
            if alias == "artifact":
                alias = "disruption"
        if alias in ALIASES:
            keys.add(ALIASES[alias][1])
    return keys


def matching_fissures(items: list[dict], topics: list[str]) -> list[dict]:
    conditions = [set(topic.split(":")[1:]) for topic in topics]
    result = []
    for item in items:
        keys = _keys(item)
        if any(required.issubset(keys) for required in conditions):
            result.append(item)
    return result


def active_fissures(payload: Any) -> dict[str, dict]:
    if not isinstance(payload, list):
        raise ValueError("Invalid fissure list")
    now = datetime.now(timezone.utc)
    result = {}
    valid = False
    for item in payload:
        if not isinstance(item, dict):
            continue
        expiry = item.get("expiry")
        identity = item.get("id")
        if not identity and item.get("node") and expiry:
            fields = ("node", "expiry", "tier", "isHard", "isStorm")
            identity = "|".join(str(item.get(key, "")) for key in fields)
        if not identity:
            continue
        valid = True
        if item.get("expired") is True or item.get("active") is False:
            continue
        if expiry:
            try:
                if datetime.fromisoformat(str(expiry).replace("Z", "+00:00")) <= now:
                    continue
            except (TypeError, ValueError):
                pass
        result[str(identity)] = item
    if payload and not valid:
        raise ValueError("Invalid fissure records")
    return result
