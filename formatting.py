from datetime import datetime, timezone
from typing import Any

MISSION_NAMES = {
    "Assassination": "刺杀",
    "Capture": "捕获",
    "Defense": "防御",
    "Disruption": "中断",
    "Excavation": "挖掘",
    "Extermination": "歼灭",
    "Hijack": "劫持",
    "Interception": "拦截",
    "Mobile Defense": "移动防御",
    "Rescue": "救援",
    "Sabotage": "破坏",
    "Spy": "间谍",
    "Survival": "生存",
    "Void Cascade": "虚空洪流",
}

FACTION_NAMES = {
    "Grineer": "Grineer",
    "Corpus": "Corpus",
    "Infested": "Infested",
    "Orokin": "Orokin",
}


def _records(payload: Any) -> list[dict[str, Any]]:
    if not isinstance(payload, list):
        return []
    return [item for item in payload if isinstance(item, dict)]


def _remaining(item: dict[str, Any]) -> str:
    expiry = item.get("expiry")
    if not expiry:
        return "剩余时间未知"
    try:
        end = datetime.fromisoformat(str(expiry).replace("Z", "+00:00"))
        seconds = int((end - datetime.now(timezone.utc)).total_seconds())
    except (TypeError, ValueError):
        return "剩余时间未知"
    if seconds <= 0:
        return "即将结束"
    hours, remainder = divmod(seconds, 3600)
    minutes = remainder // 60
    if hours:
        return f"剩余 {hours}小时{minutes}分"
    return f"剩余 {minutes}分"


def _mission_name(value: Any) -> str:
    name = str(value or "未知任务")
    return MISSION_NAMES.get(name, name)


def format_fissures(payload: Any, label: str = "") -> str:
    items = _records(payload)
    if not items:
        return f"当前没有匹配「{label}」的裂隙。" if label else "当前没有可显示的虚空裂隙。"
    items = sorted(items, key=lambda item: str(item.get("expiry", "")))
    lines = [f"当前虚空裂隙 · {label}" if label else "当前虚空裂隙"]
    for item in items[:12]:
        tier = item.get("tier", "未知")
        mission = _mission_name(item.get("missionType") or item.get("missionKey"))
        node = item.get("node", "未知节点")
        modifier = "钢铁之路" if item.get("isHard") else ""
        storm = "九重天" if item.get("isStorm") else ""
        flags = " / ".join(value for value in (modifier, storm) if value)
        suffix = f" [{flags}]" if flags else ""
        lines.append(
            f"• {tier} · {mission} · {node}{suffix} · {_remaining(item)}"
        )
    if len(items) > 12:
        lines.append(f"共 {len(items)} 个，显示最先结束的 12 个。")
    return "\n".join(lines)


def format_sortie(payload: Any) -> str:
    if not isinstance(payload, dict) or not payload:
        return "当前没有可显示的突击任务。"
    lines = [
        f"今日突击：{payload.get('boss', '未知指挥官')}",
        f"剩余时间：{_remaining(payload)}",
    ]
    variants = payload.get("variants")
    if isinstance(variants, list):
        for index, mission in enumerate(variants, start=1):
            if not isinstance(mission, dict):
                continue
            task = _mission_name(mission.get("missionType"))
            node = mission.get("node", "未知节点")
            modifier = mission.get("modifier")
            details = f"（{modifier}）" if modifier else ""
            lines.append(f"{index}. {task} · {node}{details}")
    return "\n".join(lines)


def format_arbitration(payload: Any) -> str:
    if not isinstance(payload, dict) or not payload:
        return "当前没有可显示的仲裁任务。"
    mission = _mission_name(payload.get("type"))
    node = payload.get("node", "未知节点")
    enemy = payload.get("enemy", "未知派系")
    return (
        "当前仲裁\n"
        f"• {mission} · {node}\n"
        f"• 敌人：{enemy}\n"
        f"• {_remaining(payload)}"
    )


def format_alerts(payload: Any) -> str:
    items = _records(payload)
    if not items:
        return "当前没有可显示的警报任务。"
    items = sorted(items, key=lambda item: str(item.get("expiry", "")))[:5]
    lines = ["当前警报"]
    for item in items:
        mission = item.get("mission")
        reward = item.get("reward")
        mission = mission if isinstance(mission, dict) else {}
        reward = reward if isinstance(reward, dict) else {}
        node = mission.get("node", "未知节点")
        task = _mission_name(mission.get("type"))
        rewards = reward.get("asString") or "奖励信息未知"
        lines.append(
            f"• {task} · {node}\n"
            f"  奖励：{rewards} · {_remaining(item)}"
        )
    return "\n".join(lines)


def format_invasions(payload: Any) -> str:
    items = _records(payload)
    active = [item for item in items if not item.get("completed")]
    if not active:
        return "当前没有进行中的入侵。"
    lines = ["当前进行中的入侵"]
    for item in active[:8]:
        node = item.get("node", "未知节点")
        attacker = item.get("attacker")
        defender = item.get("defender")
        attacker = attacker if isinstance(attacker, dict) else {}
        defender = defender if isinstance(defender, dict) else {}
        faction = attacker.get("faction") or "未知阵营"
        reward = attacker.get("reward")
        if not isinstance(reward, dict):
            reward = {}
        reward_text = reward.get("asString") or "无特殊奖励"
        count = item.get("count")
        goal = item.get("goal")
        progress = ""
        try:
            if goal:
                percent = max(0, min(100, int(int(count or 0) / int(goal) * 100)))
                progress = f" · 进度 {percent}%"
        except (TypeError, ValueError, ZeroDivisionError):
            pass
        lines.append(
            f"• {node} · {faction} 对 {defender.get('faction', '未知阵营')}"
            f"{progress}\n  奖励：{reward_text}"
        )
    return "\n".join(lines)


def format_void_trader(payload: Any) -> str:
    if not isinstance(payload, dict) or not payload:
        return "当前没有可显示的奸商信息。"
    character = payload.get("character") or "Baro Ki'Teer"
    location = payload.get("location") or "未知中继站"
    if not payload.get("active"):
        return (
            f"{character} 当前不在场。\n"
            f"下次到访：{payload.get('startString') or '时间未知'} · {location}"
        )
    lines = [f"{character} 正在 {location}", f"离开时间：{_remaining(payload)}"]
    inventory = payload.get("inventory")
    if isinstance(inventory, list):
        for item in inventory[:16]:
            if not isinstance(item, dict):
                continue
            name = item.get("item") or item.get("ducats") or "未知商品"
            ducats = item.get("ducats")
            credits = item.get("credits")
            price = []
            if ducats is not None:
                price.append(f"{ducats} 杜卡德")
            if credits is not None:
                price.append(f"{credits} Credits")
            suffix = f" · {' + '.join(price)}" if price else ""
            lines.append(f"• {name}{suffix}")
    return "\n".join(lines)


def format_nightwave(payload: Any) -> str:
    if not isinstance(payload, dict) or not payload:
        return "当前没有可显示的夜波信息。"
    lines = ["夜波行动"]
    tag = payload.get("tag")
    if tag:
        lines.append(str(tag))
    season = payload.get("season")
    phase = payload.get("phase")
    if season is not None:
        lines.append(f"赛季：{season}" + (f" · 阶段 {phase}" if phase else ""))
    expiry = payload.get("expiry")
    if expiry:
        lines.append(f"本期剩余：{_remaining(payload)}")
    challenges = payload.get("activeChallenges") or payload.get("challenges") or []
    if isinstance(challenges, list):
        for challenge in challenges[:10]:
            if not isinstance(challenge, dict):
                continue
            title = challenge.get("title") or challenge.get("description") or "未知挑战"
            standing = challenge.get("reputation")
            suffix = f" · {standing} 声望" if standing else ""
            lines.append(f"• {title}{suffix}")
    return "\n".join(lines)


def format_events(payload: Any) -> str:
    items = _records(payload)
    active = [item for item in items if not item.get("expired")]
    if not active:
        return "当前没有进行中的活动。"
    lines = ["当前活动"]
    for item in active[:8]:
        title = item.get("description") or item.get("name") or "未知活动"
        lines.append(f"• {title}")
        if item.get("health"):
            lines.append(f"  进度：{item['health']}")
        if item.get("expiry"):
            lines.append(f"  {_remaining(item)}")
    return "\n".join(lines)


def format_steel_path(payload: Any) -> str:
    if not isinstance(payload, dict) or not payload:
        return "当前没有可显示的钢铁之路轮换。"
    current = payload.get("currentReward") or {}
    if not isinstance(current, dict):
        current = {}
    reward = current.get("name") or current.get("asString") or "轮换奖励未知"
    lines = [f"钢铁之路：{reward}"]
    if current.get("cost") is not None:
        lines.append(f"价格：{current['cost']} Steel Essence")
    if current.get("expiry"):
        lines.append(f"轮换剩余：{_remaining(current)}")
    return "\n".join(lines)


def format_archon_hunt(payload: Any) -> str:
    if not isinstance(payload, dict) or not payload:
        return "当前没有可显示的执政官猎杀任务。"
    lines = [
        f"执政官猎杀：{payload.get('boss', '未知执政官')}",
        f"剩余时间：{_remaining(payload)}",
    ]
    variants = payload.get("variants")
    if isinstance(variants, list):
        for index, mission in enumerate(variants, start=1):
            if not isinstance(mission, dict):
                continue
            task = _mission_name(mission.get("missionType"))
            node = mission.get("node", "未知节点")
            lines.append(f"{index}. {task} · {node}")
    return "\n".join(lines)


def format_cycle(payload: Any, name: str) -> str:
    if not isinstance(payload, dict) or not payload:
        return f"当前没有可显示的{name}周期。"
    state = payload.get("state") or payload.get("shortString") or "状态未知"
    expiry = payload.get("expiry")
    suffix = f" · {_remaining(payload)}" if expiry else ""
    return f"{name}：{state}{suffix}"


def format_market_orders(payload: Any, item_name: str) -> str:
    if not isinstance(payload, dict):
        return "市场返回了无法识别的数据。"
    data = payload.get("data", payload)
    if not isinstance(data, dict):
        return "市场返回了无法识别的数据。"
    sells = _records(data.get("sell"))
    buys = _records(data.get("buy"))
    if not sells and not buys:
        return f"{item_name} 暂无在线买卖单。"

    lines = [f"Warframe.market · {item_name}"]
    if sells:
        lines.append("在线最低卖价")
        for order in sells[:5]:
            user = order.get("user")
            user = user if isinstance(user, dict) else {}
            rank = order.get("rank")
            rank_text = f" · Rank {rank}" if rank is not None else ""
            lines.append(
                f"• {order.get('platinum', '?')}p · "
                f"{user.get('ingameName', '未知玩家')}{rank_text}"
            )
    if buys:
        lines.append("在线最高收购")
        for order in buys[:5]:
            user = order.get("user")
            user = user if isinstance(user, dict) else {}
            rank = order.get("rank")
            rank_text = f" · Rank {rank}" if rank is not None else ""
            lines.append(
                f"• {order.get('platinum', '?')}p · "
                f"{user.get('ingameName', '未知玩家')}{rank_text}"
            )
    return "\n".join(lines)
