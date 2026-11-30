import asyncio
import importlib
import sys
import types
import unittest
from pathlib import Path
from unittest.mock import AsyncMock, MagicMock, patch


ROOT = Path(__file__).resolve().parents[1]
package = types.ModuleType("tenno_test")
package.__path__ = [str(ROOT)]


class Star:
    def __init__(self, context):
        self.context = context


class Event:
    unified_msg_origin = "test:GroupMessage:group"
    plain_result = staticmethod(str)

    def get_sender_id(self):
        return "user"


class At:
    def __init__(self, qq):
        self.qq = qq


class Plain:
    def __init__(self, text):
        self.text = text


def decorator(*args, **kwargs):
    return lambda fn: fn


stubs = {name: types.ModuleType(name) for name in (
    "aiohttp", "astrbot", "astrbot.api", "astrbot.api.event", "astrbot.api.web",
    "astrbot.core.star.filter.command", "astrbot.api.message_components",
)}
stubs["tenno_test"] = package
stubs["aiohttp"].ClientError = OSError
stubs["astrbot.api"].logger = MagicMock()
stubs["astrbot.api"].star = types.SimpleNamespace(Star=Star, Context=object, register=decorator)
stubs["astrbot.api.event"].AstrMessageEvent = Event
stubs["astrbot.api.event"].MessageChain = lambda: types.SimpleNamespace(message=str)
stubs["astrbot.api.event"].filter = types.SimpleNamespace(
    command=decorator, custom_filter=decorator, CustomFilter=object
)
stubs["astrbot.api.message_components"].At = At
stubs["astrbot.api.message_components"].Plain = Plain
stubs["astrbot.api.web"].request = types.SimpleNamespace(username="admin")
stubs["astrbot.api.web"].json_response = lambda data: data
stubs["astrbot.api.web"].error_response = MagicMock()
stubs["astrbot.core.star.filter.command"].GreedyStr = str
with patch.dict(sys.modules, stubs):
    main = importlib.import_module("tenno_test.main")


class FissureSubscriptions(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.context = types.SimpleNamespace(send_message=AsyncMock(return_value=True))
        self.plugin = main.WarframeHelperPlugin(self.context, {"output_mode": "text"})
        self.kv = {}
        self.plugin.get_kv_data = AsyncMock(side_effect=self.kv.get)
        self.plugin.put_kv_data = AsyncMock(side_effect=self.kv.__setitem__)
        self.plugin._ensure_subscription_task = AsyncMock()
        self.plugin._get_data = AsyncMock(return_value=([], False))
        self.event = Event()
        self.row = {"id": "1", "isHard": True, "tier": "Axi", "missionKey": "MT_SURVIVAL",
                    "missionType": "Survival", "node": "Mot", "expiry": "2099-01-01T00:00:00Z"}

    async def command(self, args):
        return (await anext(self.plugin.warframe(self.event, args)))

    def test_only_explicit_onebot_menu_mentions_match(self):
        event = MagicMock()
        event.get_platform_name.return_value = "aiocqhttp"
        event.is_private_chat.return_value = False
        event.get_self_id.return_value = "42"
        matches = main.GroupMenuMention().filter
        for parts in ([At(42), Plain(" 菜单 ")], [At(42), Plain(" 帮助")],
                      [At(42), Plain("功能菜单")]):
            event.get_messages.return_value = parts
            self.assertTrue(matches(event, {}))
        for parts in ([At(42)], [At(42), Plain("  ")], [At(42), Plain("今天玩什么")],
                      [Plain("菜单")], [At("all")],
                      [At(10), Plain("帮助")], [At(42), object()], [At(42), At(10)],
                      [At(42), Plain("/wf 裂隙")]):
            event.get_messages.return_value = parts
            self.assertFalse(matches(event, {}))
        event.get_messages.return_value = [At(42), Plain("菜单")]
        event.is_private_chat.return_value = True
        self.assertFalse(matches(event, {}))
        event.is_private_chat.return_value = False
        event.get_platform_name.return_value = "webchat"
        self.assertFalse(matches(event, {}))

    def test_direct_at_commands_match_only_known_aliases(self):
        event = MagicMock()
        event.get_platform_name.return_value = "aiocqhttp"
        event.is_private_chat.return_value = False
        event.get_self_id.return_value = "42"
        event.get_messages.return_value = [At(42), Plain(" 仲裁")]
        matcher = main.GroupCommandMention().filter
        self.assertTrue(matcher(event, {}))
        for text in ("裂隙 钢铁 生存", "订阅 希图斯", "价格 wukong_prime_set"):
            event.get_messages.return_value = [At(42), Plain(f" {text}")]
            self.assertTrue(matcher(event, {}))
        for text in ("今天玩什么", "/wf 仲裁", "帮助 额外文字"):
            event.get_messages.return_value = [At(42), Plain(f" {text}")]
            self.assertFalse(matcher(event, {}))
        event.get_messages.return_value = [At(10), Plain("仲裁")]
        self.assertFalse(matcher(event, {}))

    async def test_at_arbitration_routes_to_existing_handler_without_slash(self):
        self.plugin._get_data.return_value = ({"type": "Survival", "node": "Mot"}, False)
        self.context.get_config = lambda **kwargs: {"wake_prefix": ["/"]}
        self.event.get_platform_name = lambda: "aiocqhttp"
        self.event.is_private_chat = lambda: False
        self.event.get_self_id = lambda: "42"
        self.event.get_messages = lambda: [At(42), Plain(" 仲裁")]
        self.event.stop_event = MagicMock()
        output = [result async for result in self.plugin.mention_command(self.event)]
        self.assertIn("当前仲裁", output[0])
        self.assertIn("Mot", output[0])
        self.plugin._get_data.assert_awaited_once_with("arbitration")
        self.event.stop_event.assert_called_once()

    async def test_menu_commands_and_image_fallback(self):
        self.context.get_config = lambda **kwargs: {"wake_prefix": ["!"]}
        menu = await self.command("菜单")
        self.assertIn("兼容写法：!wf 仲裁", menu)
        self.assertIn("@机器人 仲裁", menu)
        for args in ("", "帮助", "功能菜单"):
            self.assertEqual(await self.command(args), menu)
        self.event.stop_event = MagicMock()
        self.plugin._output_mode = "image"
        self.plugin.html_render = AsyncMock(side_effect=["menu.png", RuntimeError()])
        self.event.image_result = lambda path: ("image", path)
        self.assertEqual([r async for r in self.plugin.mention_menu(self.event)], [("image", "menu.png")])
        self.event.stop_event.assert_called_once()
        self.assertEqual(await self.command("菜单"), menu)
        self.plugin._get_data.assert_not_awaited()

    async def test_commands_filter_before_limit_and_validate(self):
        self.plugin._get_data.return_value = (
            [{**self.row, "id": str(i + 2), "isHard": False, "node": "Other"} for i in range(13)]
            + [self.row], False)
        text = await self.command("裂隙 生存 axi 钢径")
        self.assertIn("Mot", text)
        self.assertNotIn("Other", text)
        self.assertIn("没有匹配", await self.command("裂隙 九重天"))
        for query in ("裂隙 钢铁 普通", "订阅 裂隙 错别字", "退订 裂隙 错别字"):
            self.assertIn("可组合", await self.command(query))

    async def test_overlapping_subscriptions_and_delivery_retry(self):
        await self.command("订阅 裂隙 钢铁生存")
        await self.command("订阅 裂隙 后纪")
        self.assertIn("钢铁 生存", await self.command("订阅列表"))
        view = await self.plugin._dashboard_data()
        self.assertEqual({s["name"] for s in view["sessions"][0]["subscriptions"]},
                         {"裂隙 · 钢铁 生存", "裂隙 · 后纪"})
        self.plugin._get_data.return_value = ([self.row], True)
        await self.plugin._check_fissures()
        self.context.send_message.assert_not_awaited()
        self.plugin._get_data.return_value = ([self.row], False)
        self.context.send_message.side_effect = [False, True]
        await self.plugin._check_fissures()
        await self.plugin._check_fissures()
        self.assertEqual(self.context.send_message.await_args.args[1].count("Mot"), 1)
        self.plugin._get_data.return_value = ([{**self.row, "eta": "2m"}], False)
        await self.plugin._check_fissures()
        self.plugin._get_data.return_value = ([], False)
        await self.plugin._check_fissures()
        self.assertEqual(self.context.send_message.await_count, 2)
        await self.command("退订 裂隙 Survival sp")
        self.assertNotIn("钢铁", await self.command("订阅列表"))
        self.assertIn("没有订阅", await self.command("退订 裂隙 sp survival"))

    async def test_legacy_baseline_and_restart(self):
        group = self.event.unified_msg_origin
        self.kv["subscriptions"] = {"fissures": [group], "fissures:steel:survival": {group: ["user"]}}
        self.plugin._subscriptions_enabled = False
        await self.plugin.initialize()
        self.plugin._get_data.return_value = ([self.row], False)
        await self.plugin._check_fissures()
        self.context.send_message.assert_not_awaited()
        self.assertEqual(self.kv[f"fissure_ids:{group}"], ["1"])
        await self.plugin.initialize()
        self.plugin._get_data.return_value = ([self.row, {**self.row, "id": "2", "node": "New"}], False)
        await self.plugin._check_fissures()
        self.assertIn("New", self.context.send_message.await_args.args[1])
        self.assertNotIn("Mot", self.context.send_message.await_args.args[1])

    async def test_filters_respect_expiry_localization_and_modes(self):
        items = [
            {**self.row, "id": "2", "isHard": False, "isStorm": True, "tier": "后纪", "missionType": "生存"},
            {**self.row, "id": "3", "expiry": "2000-01-01T00:00:00Z"},
            {**self.row, "id": "4", "expired": True},
            {**self.row, "id": "5", "active": False},
        ]
        self.plugin._get_data.return_value = (items, False)
        self.assertIn("Mot", await self.command("裂隙 虚空风暴 t4 生存"))
        self.assertIn("没有匹配", await self.command("裂隙 普通"))
        self.assertIn("没有匹配", await self.command("裂隙 钢铁"))

    async def test_raw_mission_key_with_localized_display_name(self):
        self.plugin._get_data.return_value = (
            [{**self.row, "missionKey": "MT_DEFENSE", "missionType": "防禦"}], False)
        self.assertIn("Mot", await self.command("裂隙 钢铁 防御"))

    async def test_filtered_fissures_record_counts_once(self):
        await self.command("订阅 裂隙 普通")
        self.plugin._get_data.return_value = ([self.row], False)
        await self.plugin._check_fissures()
        await self.plugin._check_fissures()
        self.context.send_message.assert_not_awaited()
        records = (await self.plugin._dashboard_data())["deliveries"]
        self.assertEqual([(r["state"], r["message"], r["umo"]) for r in records],
                         [("filtered", "新增 1 条，命中 0 条", self.event.unified_msg_origin)])

    async def test_partial_failure_retries_only_failed_group_after_restart(self):
        endpoint = "cetusCycle"
        self.plugin._get_data.return_value = ({"state": "day"}, False)
        for group in ("a", "b"):
            self.event.unified_msg_origin = group
            await self.command("订阅 希图斯")
        self.plugin._get_data.return_value = ({"state": "night"}, False)
        self.context.send_message.side_effect = lambda group, _: group == "a"
        await self.plugin._check_subscription(endpoint)
        self.assertCountEqual([c.args[0] for c in self.context.send_message.await_args_list], ["a", "b"])

        restarted = main.WarframeHelperPlugin(self.context, {"subscriptions_enabled": False})
        restarted.get_kv_data = self.plugin.get_kv_data
        restarted.put_kv_data = self.plugin.put_kv_data
        restarted._get_data = self.plugin._get_data
        await restarted.initialize()
        self.context.send_message.reset_mock()
        self.context.send_message.side_effect = [TimeoutError(), True]
        for _ in range(3):
            await restarted._check_subscription(endpoint)
        self.assertEqual([c.args[0] for c in self.context.send_message.await_args_list], ["b", "b"])

    async def test_upgrade_countdown_stale_and_round_trip(self):
        group = self.event.unified_msg_origin
        self.kv.update({"subscriptions": {"cetusCycle": [group]}, "subscription_snapshot:cetusCycle": "old"})
        self.plugin._subscriptions_enabled = False
        await self.plugin.initialize()
        for phase, eta, stale in [("day", "10m", False), ("day", "5m", False),
                                  ("night", "3m", True), ("night", "2m", False),
                                  ("day", "10m", False), ("day", "8m", False)]:
            self.plugin._get_data.return_value = ({"state": phase, "timeLeft": eta}, stale)
            await self.plugin._check_subscription("cetusCycle")
        messages = [c.args[1] for c in self.context.send_message.await_args_list]
        self.assertEqual(len(messages), 2)
        self.assertIn("night", messages[0])
        self.assertIn("day", messages[1])

    async def test_new_subscriber_does_not_ack_existing_group_and_rejoin_is_silent(self):
        self.plugin._get_data.return_value = ({"active": False}, False)
        await self.command("订阅 奸商")
        self.plugin._get_data.return_value = ({"active": True}, False)
        self.event.get_sender_id = lambda: "another"
        await self.command("订阅 奸商")
        await self.plugin._check_subscription("voidTrader")
        self.context.send_message.assert_awaited_once()
        await self.command("退订 奸商")
        self.event.get_sender_id = lambda: "user"
        await self.command("退订 奸商")
        self.plugin._get_data.return_value = ({"active": False}, False)
        await self.command("订阅 奸商")
        await self.plugin._check_subscription("voidTrader")
        self.context.send_message.assert_awaited_once()

    async def test_queryable_partial_data_does_not_replace_subscription_baseline(self):
        self.plugin._get_data.return_value = ({"state": "day"}, False)
        await self.command("订阅 希图斯")
        key = f"rotation_v1:cetusCycle:{self.event.unified_msg_origin}"
        before = self.kv[key]
        self.plugin._get_data.return_value = ({"shortString": "3m"}, False)
        self.assertIn("3m", await self.command("希图斯"))
        await self.plugin._check_subscription("cetusCycle")
        self.assertEqual(self.kv[key], before)
        self.assertEqual(self.plugin._delivery_log[-1]["state"], "source_error")
        self.context.send_message.assert_not_awaited()

    async def test_source_probe_uses_proxy_bypasses_cache_and_throttles(self):
        plugin = self.plugin
        del plugin._get_data
        plugin._proxy_url = "http://localhost:7890"
        response = MagicMock()
        response.json = AsyncMock(return_value=[self.row])
        client = MagicMock(closed=False)
        client.get.return_value.__aenter__.return_value = response
        plugin._session = client
        now = asyncio.get_running_loop().time()
        plugin._cache["fissures"] = (now, [])
        self.assertEqual(await plugin._get_data("fissures"), ([], False))
        client.get.assert_not_called()
        action = {"action": "test_data_source", "endpoint": "fissures"}
        with patch.object(main.request, "json", AsyncMock(return_value=action), create=True), \
             patch.object(main, "error_response", side_effect=lambda _, status_code: status_code):
            self.assertTrue((await plugin._dashboard_action())["ok"])
            client.get.assert_called_once_with(f"{main.API_BASE}/fissures", proxy=plugin._proxy_url)
            self.assertEqual(await plugin._dashboard_action(), 429)
            self.assertEqual(client.get.call_count, 1)
            class Forbidden(OSError):
                status = 403
            response.raise_for_status.side_effect = Forbidden("secret proxy details")
            plugin._last_probes.clear()
            self.assertEqual(await plugin._dashboard_action(), 502)
            self.assertTrue((await plugin._get_data("fissures"))[1])
            plugin._cache.clear()
            plugin._last_probes.clear()
            self.assertEqual(await plugin._dashboard_action(), 502)
        view = await plugin._dashboard_data()
        records = view["deliveries"]
        self.assertEqual([r["state"] for r in records], ["source_error", "source_stale", "source_ok"])
        self.assertIn("HTTP 403", records[0]["message"])
        self.assertNotIn("secret", str(view))
        self.context.send_message.assert_not_awaited()

    async def test_admin_test_push_independent_of_source_and_access_control(self):
        await self.command("订阅 裂隙 钢铁")
        self.plugin._get_data.reset_mock()
        endpoint = next(iter(self.plugin._subscribers))
        action = {"action": "test_push", "endpoint": endpoint, "umo": self.event.unified_msg_origin}
        with patch.object(main.request, "json", AsyncMock(return_value=action), create=True), \
             patch.object(main, "error_response", side_effect=lambda _, status_code: status_code):
            with patch.object(main.request, "username", None):
                self.assertEqual(await self.plugin._dashboard_action(), 401)
                self.assertEqual(await self.plugin._dashboard_data(), 401)
            self.context.send_message.side_effect = [False, True]
            self.assertEqual(await self.plugin._dashboard_action(), 502)
            self.assertTrue((await self.plugin._dashboard_action())["ok"])
        self.plugin._get_data.assert_not_awaited()
        self.assertEqual([r["state"] for r in self.plugin._delivery_log], ["failed", "ok"])

    def test_business_fields_ignore_noise_and_track_relevant_changes(self):
        fingerprint = main.rotation_fingerprint
        for endpoint, first, noisy, changed in [
            ("arbitration", {"id": "A", "node": "Mot"}, {"eta": "1m"}, {"id": "B"}),
            ("steelPath", {"currentReward": {"name": "A"}}, {"remaining": "1m"}, {"currentReward": {"name": "B"}}),
            ("voidTrader", {"active": False}, {"startString": "1m"}, {"active": True}),
            ("vallisCycle", {"isWarm": False}, {"shortString": "1m"}, {"isWarm": True}),
            ("nightwave", {"activeChallenges": [{"id": "A"}]}, {"timeLeft": "1m"}, {"activeChallenges": []}),
        ]:
            with self.subTest(endpoint=endpoint):
                self.assertEqual(fingerprint(endpoint, first), fingerprint(endpoint, {**first, **noisy}))
                self.assertNotEqual(fingerprint(endpoint, first), fingerprint(endpoint, {**first, **changed}))
        self.assertEqual(fingerprint("invasions", [{"id": "a", "count": 25}, {"id": "b"}]),
                         fingerprint("invasions", [{"id": "b"}, {"id": "a", "count": 26}]))
        self.assertNotEqual(fingerprint("invasions", [{"id": "a"}]),
                            fingerprint("invasions", [{"id": "a", "completed": True}]))
        with self.assertRaises(ValueError):
            fingerprint("cetusCycle", {"shortString": "2m"})
