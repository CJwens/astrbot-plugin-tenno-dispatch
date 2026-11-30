import unittest

from rendering import build_result_card

from formatting import (
    format_alerts,
    format_arbitration,
    format_archon_hunt,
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


class FormattingTests(unittest.TestCase):
    def test_format_fissures_handles_empty_data(self):
        self.assertEqual(format_fissures([]), "当前没有可显示的虚空裂隙。")

    def test_format_fissures_ignores_malformed_entries(self):
        self.assertEqual(
            format_fissures([None, "bad payload"]),
            "当前没有可显示的虚空裂隙。",
        )

    def test_format_fissures_displays_node_and_tier(self):
        result = format_fissures(
            [
                {
                    "tier": "Lith",
                    "missionType": "Capture",
                    "node": "Earth - Cambria",
                    "expiry": "2099-01-01T00:00:00.000Z",
                }
            ]
        )

        self.assertIn("Lith", result)
        self.assertIn("捕获", result)
        self.assertIn("Earth - Cambria", result)

    def test_format_sortie_handles_expected_payload(self):
        result = format_sortie(
            {
                "boss": "Kela De Thaym",
                "expiry": "2099-01-01T00:00:00.000Z",
                "variants": [
                    {
                        "missionType": "Defense",
                        "node": "Sedna - Kelashin",
                        "modifier": "Enemy Physical Enhancement",
                    }
                ],
            }
        )

        self.assertIn("Kela De Thaym", result)
        self.assertIn("防御", result)
        self.assertIn("Sedna - Kelashin", result)

    def test_format_arbitration_handles_missing_data(self):
        result = format_arbitration({})
        self.assertIn("当前没有可显示的仲裁任务", result)

    def test_format_alerts_handles_reward_and_empty_data(self):
        result = format_alerts(
            [
                {
                    "expiry": "2099-01-01T00:00:00.000Z",
                    "mission": {
                        "type": "Rescue",
                        "node": "Earth - Cervantes",
                    },
                    "reward": {"asString": "Credits Cache"},
                }
            ]
        )

        self.assertIn("救援", result)
        self.assertIn("Credits Cache", result)
        self.assertIn("当前没有可显示的警报任务", format_alerts([]))

    def test_format_alerts_handles_malformed_nested_values(self):
        result = format_alerts(
            [{"mission": None, "reward": "unexpected", "expiry": None}]
        )
        self.assertIn("未知节点", result)
        self.assertIn("奖励信息未知", result)

    def test_format_invasions_shows_faction_reward_and_progress(self):
        result = format_invasions(
            [
                {
                    "node": "Earth - Gaia",
                    "attacker": {
                        "faction": "Grineer",
                        "reward": {"asString": "Orokin Catalyst Blueprint"},
                    },
                    "defender": {"faction": "Corpus"},
                    "count": 50,
                    "goal": 100,
                }
            ]
        )
        self.assertIn("Grineer", result)
        self.assertIn("Corpus", result)
        self.assertIn("进度 50%", result)
        self.assertIn("Orokin Catalyst Blueprint", result)

    def test_format_void_trader_handles_inactive_and_active_payloads(self):
        inactive = format_void_trader(
            {"active": False, "startString": "in 2 days", "location": "Kronia"}
        )
        self.assertIn("当前不在场", inactive)
        self.assertIn("Kronia", inactive)
        active = format_void_trader(
            {
                "active": True,
                "location": "Kronia",
                "inventory": [{"item": "Primed Mod", "ducats": 400, "credits": 250000}],
            }
        )
        self.assertIn("Primed Mod", active)
        self.assertIn("400 杜卡德", active)

    def test_format_nightwave_and_events_handle_empty_and_populated_data(self):
        nightwave = format_nightwave(
            {"tag": "Series X", "activeChallenges": [{"title": "Complete missions"}]}
        )
        self.assertIn("Complete missions", nightwave)
        events = format_events(
            [{"description": "Operation Test", "expired": False}]
        )
        self.assertIn("Operation Test", events)
        self.assertIn("当前没有进行中的活动", format_events([]))

    def test_format_steel_path_archon_and_cycles(self):
        steel = format_steel_path({"currentReward": {"name": "Incarnon Genesis"}})
        archon = format_archon_hunt(
            {
                "boss": "Nira",
                "variants": [{"missionType": "Defense", "node": "Earth - Lua"}],
            }
        )
        cycle = format_cycle(
            {"state": "day", "expiry": "2099-01-01T00:00:00.000Z"}, "希图斯"
        )
        self.assertIn("Incarnon Genesis", steel)
        self.assertIn("Nira", archon)
        self.assertIn("防御", archon)
        self.assertIn("希图斯：day", cycle)

    def test_format_market_orders_handles_online_buy_and_sell_orders(self):
        result = format_market_orders(
            {
                "data": {
                    "sell": [
                        {
                            "platinum": 12,
                            "rank": 10,
                            "user": {"ingameName": "seller"},
                        }
                    ],
                    "buy": [
                        {
                            "platinum": 8,
                            "user": {"ingameName": "buyer"},
                        }
                    ],
                }
            },
            "wukong prime set",
        )
        self.assertIn("在线最低卖价", result)
        self.assertIn("12p", result)
        self.assertIn("seller", result)
        self.assertIn("在线最高收购", result)
        self.assertIn("8p", result)
        self.assertIn("buyer", result)

    def test_build_result_card_escapes_result_text(self):
        result = build_result_card(
            "alerts",
            "当前警报\n• <危险> · Node",
            "19:30",
        )
        self.assertIn("&lt;危险&gt;", result)
        self.assertIn("ALERTS", result)
