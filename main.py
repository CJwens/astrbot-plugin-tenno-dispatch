import asyncio
import re
from datetime import datetime, timezone
from sys import maxsize
from typing import Any
from urllib.parse import quote, urlparse

import aiohttp
from astrbot.api import logger, star
from astrbot.api.event import AstrMessageEvent, MessageChain, filter
from astrbot.api.message_components import At, Plain
from astrbot.api.web import error_response, json_response, request
from astrbot.core.star.filter.command import GreedyStr

from .fissures import active_fissures, filter_label, fissure_topic, is_fissure_topic, matching_fissures
from .formatting import (
    format_arbitration,
    format_archon_hunt,
    format_alerts,
    format_cycle,
    format_events,
    format_fissures,
    format_invasions,
    format_market_orders,
    format_nightwave,
    format_sortie,
    format_steel_path,
    format_void_trader,
)
from .rendering import build_result_card
from .rotations import rotation_fingerprint

PLUGIN_NAME = "astrbot_plugin_tenno_dispatch"
PLUGIN_VERSION = "0.9.4"
API_BASE = "https://api.warframestat.us/pc"
MARKET_API_BASE = "https://api.warframe.market/v2"
CACHE_SECONDS = 60
STALE_CACHE_SECONDS = 15 * 60
PROBE_INTERVAL = 30

COMMANDS = {
    "fissures": ("裂隙", "fissure", "fissures"),
    "sortie": ("突击", "突击任务", "sortie"),
    "arbitration": ("仲裁", "仲裁任务", "arbitration"),
    "alerts": ("警报", "alerts", "alert"),
    "invasions": ("入侵", "invasions", "invasion"),
    "voidTrader": ("奸商", "虚空奸商", "baro", "voidtrader"),
    "nightwave": ("夜波", "夜灵行动", "nightwave"),
    "events": ("活动", "events", "event"),
    "steelPath": ("钢铁之路", "钢铁", "steelpath"),
    "archonHunt": ("执政官", "执政官猎杀", "archonhunt"),
    "cetusCycle": ("希图斯", "地球平原", "cetus"),
    "vallisCycle": ("福尔图娜", "金星平原", "vallis"),
    "cambionCycle": ("魔胎之境", "火卫二", "cambion"),
    "duviriCycle": ("双衍王境", "duviri"),
}
HELP_ALIASES = {"帮助", "功能菜单", "菜单", "指令", "功能", "help", "menu", "commands"}
MENTION_COMMAND_ALIASES = {
    alias.lower() for aliases in COMMANDS.values() for alias in aliases
} | HELP_ALIASES | {
    "订阅", "subscribe", "退订", "取消订阅", "unsubscribe",
    "订阅列表", "subscriptions", "价格", "查价", "market", "price",
}
FORMATTERS = {
    "fissures": format_fissures,
    "sortie": format_sortie,
    "arbitration": format_arbitration,
    "alerts": format_alerts,
    "invasions": format_invasions,
    "voidTrader": format_void_trader,
    "nightwave": format_nightwave,
    "events": format_events,
    "steelPath": format_steel_path,
    "archonHunt": format_archon_hunt,
    "cetusCycle": lambda payload: format_cycle(payload, "希图斯"),
    "vallisCycle": lambda payload: format_cycle(payload, "福尔图娜"),
    "cambionCycle": lambda payload: format_cycle(payload, "魔胎之境"),
    "duviriCycle": lambda payload: format_cycle(payload, "双衍王境"),
}
ENDPOINT_NAMES = {
    "fissures": "裂隙",
    "sortie": "突击",
    "arbitration": "仲裁",
    "alerts": "警报",
    "invasions": "入侵",
    "voidTrader": "奸商",
    "nightwave": "夜波",
    "events": "活动",
    "steelPath": "钢铁之路",
    "archonHunt": "执政官猎杀",
    "cetusCycle": "希图斯",
    "vallisCycle": "福尔图娜",
    "cambionCycle": "魔胎之境",
    "duviriCycle": "双衍王境",
}


def topic_name(topic: str) -> str:
    if topic.startswith("fissures:"):
        return f"裂隙 · {filter_label(topic)}"
    return ENDPOINT_NAMES[topic]


class GroupMenuMention(filter.CustomFilter):
    def filter(self, event: AstrMessageEvent, cfg) -> bool:
        if event.get_platform_name() != "aiocqhttp" or event.is_private_chat():
            return False
        mentioned = False
        words = []
        for part in event.get_messages():
            if isinstance(part, At) and str(part.qq) == str(event.get_self_id()) and not mentioned:
                mentioned = True
            elif isinstance(part, Plain):
                words.append(part.text)
            else:
                return False
        text = "".join(words).strip().lower()
        return mentioned and text in HELP_ALIASES


def mentioned_command_text(event: AstrMessageEvent) -> str | None:
    """Return text after a leading bot mention for OneBot group commands."""
    if event.get_platform_name() != "aiocqhttp" or event.is_private_chat():
        return None
    parts = event.get_messages()
    if not parts or not isinstance(parts[0], At) or str(parts[0].qq) != str(event.get_self_id()):
        return None
    if any(not isinstance(part, Plain) for part in parts[1:]):
        return None
    return "".join(part.text for part in parts[1:]).strip()


class GroupCommandMention(filter.CustomFilter):
    def filter(self, event: AstrMessageEvent, cfg) -> bool:
        text = mentioned_command_text(event)
        if not text:
            return False
        action = text.split(maxsplit=1)[0].lower()
        return action in MENTION_COMMAND_ALIASES and action not in HELP_ALIASES


@star.register(
    PLUGIN_NAME,
    "CJwen",
    "查询星际战甲世界状态。",
    PLUGIN_VERSION,
)
class WarframeHelperPlugin(star.Star):
    """Provide lightweight Warframe world-state commands."""

    def __init__(self, context: star.Context, config: Any = None) -> None:
        super().__init__(context)
        self.config = config or {}
        self._session: aiohttp.ClientSession | None = None
        self._cache: dict[str, tuple[float, Any]] = {}
        self._cache_locks = {endpoint: asyncio.Lock() for endpoint in FORMATTERS}
        self._market_request_lock = asyncio.Lock()
        self._market_last_request = 0.0
        self._proxy_url = self._normalize_proxy(self.config.get("proxy_url", ""))
        self._output_mode = str(self.config.get("output_mode", "image")).lower()
        self._subscriptions: dict[str, set[str]] = {}
        self._subscribers: dict[str, dict[str, set[str]]] = {}
        self._paused_sessions: set[str] = set()
        self._status: dict[str, dict[str, Any]] = {}
        self._delivery_log: list[dict[str, Any]] = []
        self._last_probes: dict[str, float] = {}
        self._poll_locks = {endpoint: asyncio.Lock() for endpoint in FORMATTERS}
        self._subscription_lock = asyncio.Lock()
        self._state_lock = asyncio.Lock()
        self._subscription_task: asyncio.Task | None = None
        self._subscription_interval = self._normalize_interval(
            self.config.get("subscription_interval", 120)
        )
        self._subscription_limit = self._normalize_limit(
            self.config.get("subscription_limit", 4)
        )
        self._subscription_limit = max(1, min(14, self._subscription_limit))
        self._subscriptions_enabled = self._as_bool(
            self.config.get("subscriptions_enabled", True)
        )

    @staticmethod
    def _as_bool(value: Any) -> bool:
        if isinstance(value, str):
            return value.strip().lower() in {"1", "true", "yes", "on"}
        return bool(value)

    @staticmethod
    def _normalize_interval(value: Any) -> int:
        try:
            return max(60, min(3600, int(value)))
        except (TypeError, ValueError):
            return 120

    @staticmethod
    def _normalize_proxy(value: Any) -> str | None:
        """Accept only explicit HTTP(S) proxy URLs; an empty value means direct."""
        proxy = str(value or "").strip()
        if not proxy:
            return None
        parsed = urlparse(proxy)
        if parsed.scheme not in {"http", "https"} or not parsed.netloc:
            logger.warning(
                "Warframe proxy config ignored: expected http:// or https:// URL"
            )
            return None
        return proxy

    @staticmethod
    def _normalize_limit(value: Any) -> int:
        try:
            return max(1, min(20, int(value)))
        except (TypeError, ValueError):
            return 10

    @staticmethod
    def _subscription_endpoint(value: str) -> str | None:
        aliases = {
            alias: key
            for key, values in COMMANDS.items()
            for alias in values
        }
        return aliases.get(value.strip().lower())

    async def initialize(self) -> None:
        """Restore subscriptions and register the embedded management view APIs."""
        stored = await self.get_kv_data("subscriptions", {})
        if isinstance(stored, dict):
            for endpoint, sessions in stored.items():
                if endpoint not in FORMATTERS and not is_fissure_topic(endpoint):
                    continue
                self._subscribers[endpoint] = {}
                if isinstance(sessions, list):
                    # Migrate the 0.7.0 endpoint -> session list format.
                    for umo in sessions:
                        if isinstance(umo, str):
                            self._subscribers[endpoint][umo] = {"legacy:unknown"}
                elif isinstance(sessions, dict):
                    for umo, users in sessions.items():
                        if isinstance(umo, str) and isinstance(users, list):
                            self._subscribers[endpoint][umo] = {
                                str(user) for user in users if user
                            }
            self._refresh_subscription_sessions()
        paused = await self.get_kv_data("paused_sessions", [])
        if isinstance(paused, list):
            self._paused_sessions = {str(umo) for umo in paused if isinstance(umo, str)}
        if stored:
            await self._save_subscriptions()
        register_web_api = getattr(self.context, "register_web_api", None)
        if callable(register_web_api):
            register_web_api(
                f"/{PLUGIN_NAME}/dashboard",
                self._dashboard_data,
                ["GET"],
                "Tenno Dispatch dashboard data",
            )
            register_web_api(
                f"/{PLUGIN_NAME}/dashboard/action",
                self._dashboard_action,
                ["POST"],
                "Manage Tenno Dispatch subscriptions",
            )
        else:
            logger.warning("AstrBot does not support plugin views; dashboard APIs skipped")
        if self._subscriptions_enabled and any(self._subscriptions.values()):
            self._subscription_task = asyncio.create_task(
                self._subscription_loop(), name=f"{PLUGIN_NAME}-subscriptions"
            )

    def _record_delivery(
        self, endpoint: str, state: str, message: str, umo: str | None = None
    ) -> None:
        self._delivery_log.append(
            {
                "time": datetime.now(timezone.utc).isoformat(),
                "endpoint": endpoint,
                "name": topic_name(endpoint),
                "state": state,
                "message": message,
                "umo": umo,
            }
        )
        del self._delivery_log[:-20]

    async def _dashboard_data(self):
        """Return only subscription metadata needed by the embedded admin page."""
        if not request.username:
            return error_response("请先登录 AstrBot WebUI。", status_code=401)
        sessions: dict[str, dict[str, Any]] = {}
        for endpoint, records in self._subscribers.items():
            for umo, subscribers in records.items():
                session = sessions.setdefault(
                    umo,
                    {
                        "umo": umo,
                        "paused": umo in self._paused_sessions,
                        "subscriptions": [],
                    },
                )
                session["subscriptions"].append(
                    {
                        "endpoint": endpoint,
                        "name": topic_name(endpoint),
                        "subscribers": sorted(subscribers),
                    }
                )

        for session in sessions.values():
            session["subscriptions"].sort(key=lambda item: item["name"])

        return json_response(
            {
                "version": PLUGIN_VERSION,
                "enabled": self._subscriptions_enabled,
                "interval": self._subscription_interval,
                "summary": {
                    "sessions": len(sessions),
                    "paused": sum(1 for item in sessions.values() if item["paused"]),
                    "subscriptions": sum(
                        len(item["subscriptions"]) for item in sessions.values()
                    ),
                    "subscribers": sum(
                        len(subscription["subscribers"])
                        for item in sessions.values()
                        for subscription in item["subscriptions"]
                    ),
                },
                "sessions": sorted(sessions.values(), key=lambda item: item["umo"]),
                "sources": [
                    {
                        "endpoint": endpoint,
                        "name": ENDPOINT_NAMES.get(endpoint, endpoint),
                        **self._status.get(endpoint, {"state": "unknown"}),
                    }
                    for endpoint in FORMATTERS
                ]
                + [
                    {
                        "endpoint": "warframe_market",
                        "name": "Warframe.market",
                        **self._status.get("warframe_market", {"state": "unknown"}),
                    }
                ],
                "deliveries": list(reversed(self._delivery_log)),
            }
        )

    async def _dashboard_action(self):
        """Apply a validated action from the authenticated plugin page bridge."""
        if not request.username:
            return error_response("请先登录 AstrBot WebUI。", status_code=401)
        payload = await request.json(default={})
        if not isinstance(payload, dict):
            return error_response("请求内容无效。", status_code=400)

        action = payload.get("action")
        endpoint = payload.get("endpoint")
        umo = payload.get("umo")
        subscriber = payload.get("subscriber")
        if not isinstance(action, str) or action not in {
            "pause",
            "resume",
            "remove_session",
            "remove_subscription",
            "remove_subscriber",
            "test_push",
            "test_data_source",
        }:
            return error_response("不支持的管理操作。", status_code=400)
        if action != "test_data_source" and (
            not isinstance(umo, str) or not umo or len(umo) > 512
        ):
            return error_response("会话标识无效。", status_code=400)
        if action in {
            "remove_subscription",
            "remove_subscriber",
            "test_push",
            "test_data_source",
        }:
            if not isinstance(endpoint, str) or (
                endpoint not in FORMATTERS and not is_fissure_topic(endpoint)
            ):
                return error_response("数据类别无效。", status_code=400)
        if action == "test_data_source":
            source_endpoint = (
                "fissures" if is_fissure_topic(endpoint) else endpoint
            )
            now = asyncio.get_running_loop().time()
            last = self._last_probes.get(source_endpoint)
            if last is not None and now - last < PROBE_INTERVAL:
                return error_response("同一数据源每 30 秒可测试一次。", status_code=429)
            self._last_probes[source_endpoint] = now
            try:
                _, stale = await self._get_data(source_endpoint, force=True)
            except (aiohttp.ClientError, asyncio.TimeoutError, ValueError):
                return error_response("数据源请求失败，请查看最近记录。", status_code=502)
            if stale:
                return error_response("实时请求失败，现有数据来自缓存。", status_code=502)
            self._record_delivery(source_endpoint, "source_ok", "实时请求成功。")
            return json_response({"ok": True, "action": action})

        async with self._state_lock:
            previous_subscribers = {
                key: {session: set(users) for session, users in records.items()}
                for key, records in self._subscribers.items()
            }
            previous_paused = set(self._paused_sessions)
            records = self._subscribers.get(endpoint, {}) if isinstance(endpoint, str) else {}
            if action == "pause":
                if umo not in self._all_subscription_sessions():
                    return error_response("该会话当前没有订阅。", status_code=404)
                self._paused_sessions.add(umo)
            elif action == "resume":
                self._paused_sessions.discard(umo)
            elif action == "remove_session":
                for session_endpoint, session_records in tuple(self._subscribers.items()):
                    session_records.pop(umo, None)
                    if not session_records:
                        self._subscribers.pop(session_endpoint, None)
                self._paused_sessions.discard(umo)
            elif action == "remove_subscription":
                records.pop(umo, None)
                if not records:
                    self._subscribers.pop(endpoint, None)
                if umo not in self._all_subscription_sessions():
                    self._paused_sessions.discard(umo)
            elif action == "remove_subscriber":
                if not isinstance(subscriber, str) or not subscriber:
                    return error_response("订阅者标识无效。", status_code=400)
                if subscriber == "legacy:unknown":
                    return error_response("无法单独移除来源未知的历史订阅。", status_code=409)
                users = records.get(umo)
                if users is None or subscriber not in users:
                    return error_response("找不到该订阅者。", status_code=404)
                users.discard(subscriber)
                if not users:
                    records.pop(umo, None)
                if not records:
                    self._subscribers.pop(endpoint, None)
                if umo not in self._all_subscription_sessions():
                    self._paused_sessions.discard(umo)
            elif action == "test_push":
                if umo in self._paused_sessions:
                    return error_response("该会话推送已暂停，请先恢复后再测试。", status_code=409)
                if umo not in records:
                    return error_response("该会话没有订阅此类别。", status_code=404)
                sent = await self._send_notice(
                    endpoint, umo, f"天诺通讯测试推送 · {topic_name(endpoint)}", "群测试"
                )
                if not sent:
                    return error_response("测试推送失败，请查看最近记录。", status_code=502)
                return json_response({"ok": True, "action": action})

            try:
                await self._save_subscriptions()
            except Exception as exc:
                self._subscribers = previous_subscribers
                self._paused_sessions = previous_paused
                self._refresh_subscription_sessions()
                logger.exception(
                    "Warframe dashboard action persistence failed: action=%s error=%s",
                    action,
                    type(exc).__name__,
                )
                return error_response("保存失败，操作未能持久化。", status_code=500)
            self._refresh_subscription_sessions()
        await self._ensure_subscription_task()
        return json_response({"ok": True, "action": action})

    def _all_subscription_sessions(self) -> set[str]:
        return {
            umo
            for records in self._subscribers.values()
            for umo in records
        }

    async def _change_subscription(
        self, endpoint: str, umo: str, sender_id: str, subscribe: bool
    ) -> tuple[bool, bool]:
        """Change one person's subscription without duplicating session delivery."""
        async with self._state_lock:
            previous_subscribers = {
                key: {session: set(users) for session, users in records.items()}
                for key, records in self._subscribers.items()
            }
            previous_paused = set(self._paused_sessions)
            records = self._subscribers.get(endpoint, {})
            already_in_session = umo in records
            users = records.get(umo, set())
            already_subscribed = sender_id in users

            if subscribe:
                session_categories = sum(
                    umo in sessions for sessions in self._subscriptions.values()
                )
                if not already_in_session and session_categories >= self._subscription_limit:
                    return False, False
                if is_fissure_topic(endpoint) and not any(
                    umo in sessions and is_fissure_topic(key)
                    for key, sessions in self._subscriptions.items()
                ):
                    await self.put_kv_data(f"fissure_ids:{umo}", None)
                elif not is_fissure_topic(endpoint) and not already_in_session:
                    await self.put_kv_data(f"rotation_v1:{endpoint}:{umo}", None)
                records = self._subscribers.setdefault(endpoint, {})
                users = records.setdefault(umo, set())
                users.add(sender_id)
            else:
                users.discard(sender_id)
                if not users:
                    records.pop(umo, None)
                if not records:
                    self._subscribers.pop(endpoint, None)
                if umo not in self._all_subscription_sessions():
                    self._paused_sessions.discard(umo)

            self._refresh_subscription_sessions()
            try:
                await self._save_subscriptions()
            except Exception:
                self._subscribers = previous_subscribers
                self._paused_sessions = previous_paused
                self._refresh_subscription_sessions()
                raise
            return True, already_subscribed

    def _refresh_subscription_sessions(self) -> None:
        sessions: dict[str, set[str]] = {}
        for endpoint, records in self._subscribers.items():
            sessions[endpoint] = set(records)
        self._subscriptions = sessions

    async def _save_subscriptions(self) -> None:
        async with self._subscription_lock:
            await self.put_kv_data(
                "subscriptions",
                {
                    endpoint: {
                        umo: sorted(users)
                        for umo, users in sessions.items()
                        if users
                    }
                    for endpoint, sessions in self._subscribers.items()
                    if sessions
                },
            )
            await self.put_kv_data("paused_sessions", sorted(self._paused_sessions))

    async def _ensure_subscription_task(self) -> None:
        if (
            self._subscriptions_enabled
            and (self._subscription_task is None or self._subscription_task.done())
            and any(self._subscriptions.values())
        ):
            self._subscription_task = asyncio.create_task(
                self._subscription_loop(), name=f"{PLUGIN_NAME}-subscriptions"
            )

    async def _subscription_loop(self) -> None:
        try:
            while self._subscriptions_enabled and any(self._subscriptions.values()):
                await asyncio.sleep(self._subscription_interval)
                checked_fissures = False
                for endpoint in tuple(self._subscriptions):
                    active_sessions = (
                        self._subscriptions.get(endpoint, set())
                        - self._paused_sessions
                    )
                    if not active_sessions:
                        continue
                    try:
                        if is_fissure_topic(endpoint):
                            if not checked_fissures:
                                checked_fissures = True
                                await self._check_fissures()
                        else:
                            await self._check_subscription(endpoint)
                    except asyncio.CancelledError:
                        raise
                    except Exception as exc:
                        logger.warning(
                            "Warframe subscription check failed: endpoint=%s error=%s",
                            endpoint,
                            type(exc).__name__,
                        )
        except asyncio.CancelledError:
            raise

    async def _check_fissures(self, *, prime: str | None = None) -> None:
        async with self._poll_locks["fissures"]:
            if prime and await self.get_kv_data(f"fissure_ids:{prime}", None) is not None:
                return
            payload, stale = await self._get_data("fissures")
            if stale:
                return
            current = active_fissures(payload)
            ids = sorted(current)
            groups = {
                umo for topic, sessions in self._subscriptions.items() if is_fissure_topic(topic)
                for umo in sessions
            }
            for umo in ({prime} if prime else groups) - self._paused_sessions:
                key = f"fissure_ids:{umo}"
                previous = await self.get_kv_data(key, None)
                if previous == ids:
                    continue
                topics = [topic for topic, sessions in self._subscriptions.items()
                          if umo in sessions and is_fissure_topic(topic)]
                if not topics or umo in self._paused_sessions:
                    continue
                if isinstance(previous, list) and not prime:
                    seen = set(previous)
                    added = [item for identity, item in current.items() if identity not in seen]
                    rows = matching_fissures(added, topics)
                    counts = f"新增 {len(added)} 条，命中 {len(rows)} 条"
                    if rows:
                        text = format_fissures(rows).replace("当前虚空裂隙", "新增虚空裂隙", 1)
                        if not await self._send_notice("fissures", umo, text, counts):
                            continue
                    elif added:
                        self._record_delivery("fissures", "filtered", counts, umo)
                await self.put_kv_data(key, ids)

    async def _send_notice(self, endpoint: str, umo: str, text: str, detail: str) -> bool:
        try:
            sent = await self.context.send_message(umo, MessageChain().message(text))
            if sent is not False:
                self._record_delivery(endpoint, "ok", detail, umo)
                return True
            error = "未找到匹配的平台"
        except Exception as exc:
            error = type(exc).__name__
        self._record_delivery(endpoint, "failed", f"{detail} · {error}", umo)
        logger.warning("Warframe delivery failed: endpoint=%s error=%s", endpoint, error)
        return False

    async def _check_subscription(self, endpoint: str, *, prime: str | None = None) -> None:
        async with self._poll_locks[endpoint]:
            if prime and await self.get_kv_data(f"rotation_v1:{endpoint}:{prime}", None) is not None:
                return
            payload, stale = await self._get_data(endpoint)
            if stale:
                return
            try:
                fingerprint = rotation_fingerprint(endpoint, payload)
            except ValueError:
                self._record_delivery(endpoint, "source_error", "缺少有效轮换字段，已跳过本次订阅检查。")
                return
            sessions = (prime,) if prime else tuple(self._subscriptions.get(endpoint, ()))
            for umo in sessions:
                async with self._state_lock:
                    if umo in self._paused_sessions or umo not in self._subscriptions.get(endpoint, ()):
                        continue
                    key = f"rotation_v1:{endpoint}:{umo}"
                    previous = await self.get_kv_data(key, None)
                    if previous == fingerprint:
                        continue
                    if previous is not None:
                        if prime:
                            continue
                        notice = f"星图数据有更新\n{FORMATTERS[endpoint](payload)}"
                        if not await self._send_notice(endpoint, umo, notice, "轮换更新"):
                            continue
                    await self.put_kv_data(key, fingerprint)

    async def _get_data(self, endpoint: str, *, force: bool = False) -> tuple[Any, bool]:
        """Fetch a world-state endpoint and return data plus stale-cache status."""
        request_url = f"{API_BASE}/{endpoint}"
        now = asyncio.get_running_loop().time()
        cached = self._cache.get(endpoint)
        if not force and cached and now - cached[0] < CACHE_SECONDS:
            return cached[1], self._status.get(endpoint, {}).get("state") == "stale"

        lock = self._cache_locks[endpoint]
        async with lock:
            now = asyncio.get_running_loop().time()
            cached = self._cache.get(endpoint)
            if not force and cached and now - cached[0] < CACHE_SECONDS:
                return cached[1], self._status.get(endpoint, {}).get("state") == "stale"

            if self._session is None or self._session.closed:
                timeout = aiohttp.ClientTimeout(total=8)
                self._session = aiohttp.ClientSession(
                    timeout=timeout,
                    headers={
                        "Accept": "application/json",
                        "Accept-Language": "zh-CN,zh;q=0.9,en;q=0.6",
                        "User-Agent": f"{PLUGIN_NAME}/{PLUGIN_VERSION}",
                    },
                    trust_env=False,
                )

            try:
                async with self._session.get(
                    request_url,
                    proxy=self._proxy_url,
                ) as response:
                    response.raise_for_status()
                    payload = await response.json(content_type=None)
                if endpoint == "fissures":
                    active_fissures(payload)
                elif endpoint in {"events", "alerts", "invasions"}:
                    if not isinstance(payload, list):
                        raise ValueError("Invalid world-state list")
                elif not isinstance(payload, dict) or "error" in payload:
                    raise ValueError("Invalid world-state object")
                self._cache[endpoint] = (asyncio.get_running_loop().time(), payload)
                self._status[endpoint] = {
                    "state": "ok",
                    "last_success": datetime.now(timezone.utc).isoformat(),
                    "last_error": None,
                }
                return payload, False
            except (aiohttp.ClientError, asyncio.TimeoutError, ValueError) as exc:
                status = getattr(exc, "status", None)
                error = f"HTTP {status}" if status else type(exc).__name__
                self._status[endpoint] = {
                    "state": "error",
                    "last_error_at": datetime.now(timezone.utc).isoformat(),
                    "last_error": type(exc).__name__,
                    "http_status": status,
                }
                logger.warning(
                    "Warframe data request failed: endpoint=%s url=%s status=%s error=%s",
                    endpoint,
                    request_url,
                    getattr(exc, "status", None),
                    type(exc).__name__,
                )
                cached = self._cache.get(endpoint)
                now = asyncio.get_running_loop().time()
                if cached and now - cached[0] <= STALE_CACHE_SECONDS:
                    self._status[endpoint]["state"] = "stale"
                    self._status[endpoint]["cache_age_seconds"] = int(now - cached[0])
                    self._record_delivery(endpoint, "source_stale", f"{error} · 缓存 {int(now - cached[0])} 秒")
                    logger.info(
                        "Warframe world-state stale cache used: endpoint=%s age_seconds=%d",
                        endpoint,
                        int(now - cached[0]),
                    )
                    return cached[1], True
                self._record_delivery(endpoint, "source_error", error)
                raise

    async def _get_market_orders(self, item_slug: str) -> tuple[Any, bool]:
        """Fetch public top orders with per-item caching and a global 3 rps cap."""
        cache_key = f"market:{item_slug}"
        now = asyncio.get_running_loop().time()
        cached = self._cache.get(cache_key)
        if cached and now - cached[0] < CACHE_SECONDS:
            return cached[1], False

        lock = self._cache_locks.setdefault(cache_key, asyncio.Lock())
        async with lock:
            now = asyncio.get_running_loop().time()
            cached = self._cache.get(cache_key)
            if cached and now - cached[0] < CACHE_SECONDS:
                return cached[1], False
            if self._session is None or self._session.closed:
                timeout = aiohttp.ClientTimeout(total=8)
                self._session = aiohttp.ClientSession(
                    timeout=timeout,
                    headers={
                        "Accept": "application/json",
                        "User-Agent": f"{PLUGIN_NAME}/{PLUGIN_VERSION} (AstrBot plugin)",
                    },
                    trust_env=False,
                )

            request_url = (
                f"{MARKET_API_BASE}/orders/item/"
                f"{quote(item_slug, safe='')}/top"
            )
            try:
                async with self._market_request_lock:
                    elapsed = (
                        asyncio.get_running_loop().time()
                        - self._market_last_request
                    )
                    if elapsed < 1 / 3:
                        await asyncio.sleep(1 / 3 - elapsed)
                    self._market_last_request = asyncio.get_running_loop().time()
                    async with self._session.get(
                        request_url,
                        headers={"Platform": "pc"},
                        proxy=self._proxy_url,
                    ) as response:
                        response.raise_for_status()
                        payload = await response.json(content_type=None)
                self._cache[cache_key] = (
                    asyncio.get_running_loop().time(),
                    payload,
                )
                self._status["warframe_market"] = {
                    "state": "ok",
                    "last_success": datetime.now(timezone.utc).isoformat(),
                    "last_error": None,
                }
                return payload, False
            except (aiohttp.ClientError, asyncio.TimeoutError, ValueError) as exc:
                self._status["warframe_market"] = {
                    "state": "error",
                    "last_error_at": datetime.now(timezone.utc).isoformat(),
                    "last_error": type(exc).__name__,
                    "http_status": getattr(exc, "status", None),
                }
                logger.warning(
                    "Warframe market request failed: status=%s error=%s",
                    getattr(exc, "status", None),
                    type(exc).__name__,
                )
                cached = self._cache.get(cache_key)
                now = asyncio.get_running_loop().time()
                if cached and now - cached[0] <= STALE_CACHE_SECONDS:
                    self._status["warframe_market"]["state"] = "stale"
                    self._status["warframe_market"]["cache_age_seconds"] = int(
                        now - cached[0]
                    )
                    return cached[1], True
                raise

    async def _menu_result(self, event: AstrMessageEvent):
        prefixes = self.context.get_config(umo=event.unified_msg_origin).get("wake_prefix", ["/"])
        prefix = next((p for p in prefixes if isinstance(p, str)), "/")
        cmd = f"{prefix}wf"
        menu = (
            "天诺通讯 · 功能菜单\n"
            "【世界状态】\n"
            "@机器人 仲裁　也可查突击、警报、入侵、活动\n"
            "@机器人 裂隙 钢铁 后纪 生存\n"
            "其他类别　奸商、夜波、钢铁之路、执政官\n"
            f"兼容写法：{cmd} 仲裁\n"
            "【开放世界】\n"
            "@机器人 希图斯　也可查福尔图娜、魔胎之境、双衍王境\n"
            "【市场查价】\n"
            "@机器人 价格 wukong_prime_set\n"
            "【订阅提醒】\n"
            "@机器人 订阅 裂隙 钢铁 生存\n"
            "@机器人 退订 裂隙 钢铁 生存\n"
            "@机器人 订阅列表"
        )
        if self._output_mode == "image":
            try:
                image = await self.html_render(
                    build_result_card("menu", menu, ""), {},
                    options={"type": "png", "full_page": True, "scale": "css"},
                )
                return event.image_result(image)
            except Exception as exc:
                logger.warning("Warframe menu render failed: error=%s", type(exc).__name__)
        return event.plain_result(menu)

    @filter.custom_filter(GroupMenuMention, priority=maxsize)
    async def mention_menu(self, event: AstrMessageEvent):
        """Show the Warframe menu for an explicit QQ group help request."""
        yield await self._menu_result(event)
        event.stop_event()

    @filter.custom_filter(GroupCommandMention, priority=maxsize - 1)
    async def mention_command(self, event: AstrMessageEvent):
        """Route an explicit @bot command to the regular command handler."""
        arguments = mentioned_command_text(event)
        if arguments:
            async for result in self.warframe(event, arguments):
                yield result
        event.stop_event()

    @filter.command("wf")
    async def warframe(
        self,
        event: AstrMessageEvent,
        arguments: GreedyStr,
    ):
        """Show Warframe world state for the requested category."""
        aliases = {
            alias: key for key, values in COMMANDS.items() for alias in values
        }
        words = arguments.split(maxsplit=1)
        action = words[0].lower() if words else ""
        target = words[1] if len(words) > 1 else ""
        command = action.lower()
        if not command or command in HELP_ALIASES:
            yield await self._menu_result(event)
            return

        if command in {"订阅", "subscribe", "退订", "取消订阅", "unsubscribe"}:
            category, _, conditions = target.partition(" ")
            endpoint = self._subscription_endpoint(category)
            if not self._subscriptions_enabled:
                yield event.plain_result("订阅功能当前已在插件配置中关闭。")
                return
            if endpoint == "fissures":
                try:
                    endpoint = fissure_topic(conditions)
                except ValueError as exc:
                    yield event.plain_result(str(exc))
                    return
            elif conditions:
                yield event.plain_result("只有裂隙支持附加筛选条件。")
                return
            if endpoint is None:
                yield event.plain_result(
                    "请指定已支持类别，例如：裂隙、入侵、奸商、夜波或希图斯。"
                )
                return
            umo = event.unified_msg_origin
            sender_id = str(getattr(event, "get_sender_id", lambda: "")() or "")
            if not sender_id:
                sender_id = "legacy:unknown"
            if command in {"退订", "取消订阅", "unsubscribe"}:
                try:
                    _, existed = await self._change_subscription(endpoint, umo, sender_id, False)
                except Exception as exc:
                    logger.error(
                        "Warframe unsubscribe persistence failed: endpoint=%s error=%s",
                        endpoint,
                        type(exc).__name__,
                    )
                    yield event.plain_result("保存失败，暂时无法取消订阅。")
                    return
                yield event.plain_result(
                    f"已取消订阅{topic_name(endpoint)}。" if existed
                    else f"你在本会话没有订阅「{topic_name(endpoint)}」。"
                )
                return
            try:
                allowed, already_subscribed = await self._change_subscription(
                    endpoint, umo, sender_id, True
                )
            except Exception as exc:
                logger.error(
                    "Warframe subscription persistence failed: endpoint=%s error=%s",
                    endpoint,
                    type(exc).__name__,
                )
                yield event.plain_result("保存失败，暂时无法订阅。")
                return
            if not allowed:
                yield event.plain_result(
                    f"每个会话最多订阅 {self._subscription_limit} 项。"
                )
                return
            try:
                if is_fissure_topic(endpoint):
                    await self._check_fissures(prime=umo)
                else:
                    await self._check_subscription(endpoint, prime=umo)
            except Exception as exc:
                logger.warning(
                    "Warframe subscription baseline failed: endpoint=%s error=%s",
                    endpoint,
                    type(exc).__name__,
                )
            await self._ensure_subscription_task()
            state = "已经订阅" if already_subscribed else "已订阅"
            yield event.plain_result(f"{state}{topic_name(endpoint)}。")
            return

        if command in {"订阅列表", "subscriptions"}:
            umo = event.unified_msg_origin
            names = [
                topic_name(endpoint)
                for endpoint, sessions in self._subscribers.items()
                if umo in sessions
                and (
                    "legacy:unknown" in sessions[umo]
                    or str(getattr(event, "get_sender_id", lambda: "")() or "")
                    in sessions[umo]
                )
            ]
            yield event.plain_result(
                "当前会话订阅：" + ("、".join(names) if names else "暂无")
            )
            return

        if command in {"价格", "查价", "market", "price"}:
            slug = (target or "").strip().lower()
            if not slug or not re.fullmatch(r"[a-z0-9_]+", slug):
                yield event.plain_result(
                    "请提供 Warframe.market 物品 slug，例如：wf 价格 wukong_prime_set"
                )
                return
            try:
                payload, is_stale = await self._get_market_orders(slug)
            except (aiohttp.ClientError, asyncio.TimeoutError, ValueError):
                yield event.plain_result("市场数据暂时不可用，请稍后再试。")
                return
            updated_at = datetime.now(timezone.utc).astimezone().strftime("%H:%M")
            result = format_market_orders(payload, slug.replace("_", " "))
            if is_stale:
                result += "\n（市场暂时不可用，以下为缓存数据）"
            else:
                result += f"\n查询时间：{updated_at}"
            if self._output_mode == "image":
                try:
                    image = await self.html_render(
                        build_result_card("market", result, updated_at, is_stale),
                        {},
                        options={
                            "type": "png",
                            "full_page": True,
                            "scale": "css",
                        },
                    )
                    yield event.image_result(image)
                    return
                except Exception as exc:
                    logger.warning(
                        "Warframe market card render failed: error=%s",
                        type(exc).__name__,
                    )
            yield event.plain_result(result)
            return

        endpoint = aliases.get(action.lower())
        if endpoint is None:
            yield event.plain_result("未知类别。发送 wf 帮助 查看可用命令。")
            return

        topic = endpoint
        if endpoint == "fissures":
            try:
                topic = fissure_topic(target)
            except ValueError as exc:
                yield event.plain_result(str(exc))
                return
        try:
            payload, is_stale = await self._get_data(endpoint)
            if endpoint == "fissures":
                items = matching_fissures(list(active_fissures(payload).values()), [topic])
                result = format_fissures(items, filter_label(topic))
            else:
                result = FORMATTERS[endpoint](payload)
        except (aiohttp.ClientError, asyncio.TimeoutError, ValueError):
            yield event.plain_result("数据暂时不可用，请稍后再试。")
            return

        updated_at = datetime.now(timezone.utc).astimezone().strftime("%H:%M")
        if is_stale:
            result += "\n（数据源暂不可用，以下为缓存数据）"
        else:
            result += f"\n查询时间：{updated_at}"
        if self._output_mode == "image":
            try:
                image = await self.html_render(
                    build_result_card(endpoint, result, updated_at, is_stale),
                    {},
                    options={
                        "type": "png",
                        "full_page": True,
                        "scale": "css",
                    },
                )
                yield event.image_result(image)
                return
            except Exception as exc:
                logger.warning(
                    "Warframe result card render failed: endpoint=%s error=%s",
                    endpoint,
                    type(exc).__name__,
                )
        yield event.plain_result(result)

    async def terminate(self) -> None:
        """Close the shared HTTP session during plugin shutdown."""
        if self._subscription_task and not self._subscription_task.done():
            self._subscription_task.cancel()
            try:
                await self._subscription_task
            except asyncio.CancelledError:
                pass
        if self._session and not self._session.closed:
            await self._session.close()
