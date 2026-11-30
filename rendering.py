from html import escape
from typing import Any


ENDPOINT_TITLES = {
    "menu": ("天诺通讯 · 功能菜单", "TENNO DISPATCH"),
    "fissures": ("虚空裂隙", "VOID FISSURES"),
    "sortie": ("今日突击", "DAILY SORTIE"),
    "arbitration": ("当前仲裁", "ARBITRATION"),
    "alerts": ("当前警报", "ALERTS"),
    "invasions": ("当前入侵", "INVASIONS"),
    "voidTrader": ("虚空奸商", "VOID TRADER"),
    "nightwave": ("夜波行动", "NIGHTWAVE"),
    "events": ("当前活动", "EVENTS"),
    "steelPath": ("钢铁之路", "STEEL PATH"),
    "archonHunt": ("执政官猎杀", "ARCHON HUNT"),
    "cetusCycle": ("希图斯周期", "CETUS CYCLE"),
    "vallisCycle": ("福尔图娜周期", "VALLIS CYCLE"),
    "cambionCycle": ("魔胎之境周期", "CAMBION CYCLE"),
    "duviriCycle": ("双衍王境周期", "DUVIRI CYCLE"),
    "market": ("市场行情", "WARFRAME MARKET"),
}


def _line_class(line: str) -> str:
    if line.startswith("【") and line.endswith("】"):
        return "section"
    if line.startswith("•"):
        return "item"
    if line[:2].rstrip(".").isdigit() or line[:1].isdigit():
        return "item rank"
    if line.startswith("奖励：") or line.startswith("  奖励："):
        return "detail"
    return "summary"


def build_result_card(
    endpoint: str,
    result: str,
    updated_at: str,
    is_stale: bool = False,
) -> str:
    """Build a self-contained HTML card for AstrBot's built-in renderer."""
    title, eyebrow = ENDPOINT_TITLES.get(endpoint, ("天诺通讯", "TENNO DISPATCH"))
    lines = [line for line in result.splitlines() if line.strip()]
    if lines and lines[0] == title:
        lines = lines[1:]

    rendered_lines = []
    for line in lines:
        rendered_lines.append(
            f'<div class="line {_line_class(line)}">{escape(line.strip())}</div>'
        )
    status = "缓存数据" if is_stale else "实时查询"
    status_class = "stale" if is_stale else "live"
    footer = (
        "数据源暂时不可用，以下内容来自缓存"
        if is_stale
        else f"更新于 {escape(updated_at)} · 国际服 PC"
    )
    if endpoint == "menu":
        status = "国际服 PC"
        footer = "天诺通讯 · 星际战甲群聊助手"
    return f"""<!doctype html>
<html lang="zh-CN">
<head>
<meta charset="utf-8">
<style>
* {{ box-sizing: border-box; }}
html, body {{ margin: 0; padding: 0; background: #0a1018; }}
body {{
  width: 1000px;
  min-height: 360px;
  color: #eaf2f7;
  font-family: "Microsoft YaHei", "Noto Sans CJK SC", Arial, sans-serif;
}}
.canvas {{
  position: relative;
  overflow: hidden;
  min-height: 360px;
  padding: 42px 54px 34px;
  background: #0b121c;
}}
.backdrop {{
  position: absolute;
  inset: 0;
  width: 100%;
  height: 100%;
  opacity: .72;
}}
.grid {{
  position: absolute;
  inset: 0;
  opacity: .14;
  background-image: linear-gradient(90deg, #91d8e8 1px, transparent 1px),
                    linear-gradient(#91d8e8 1px, transparent 1px);
  background-size: 64px 64px;
  transform: perspective(500px) rotateX(56deg) scale(1.25) translateY(80px);
  transform-origin: center bottom;
}}
.panel {{
  position: relative;
  z-index: 2;
  min-height: 284px;
  padding: 30px 34px 26px;
  border: 1px solid rgba(162, 220, 230, .32);
  border-left: 5px solid #6ed7da;
  background: rgba(12, 22, 33, .92);
  box-shadow: 0 20px 50px rgba(0, 0, 0, .38);
}}
.head {{
  display: flex;
  align-items: flex-start;
  justify-content: space-between;
  gap: 24px;
  padding-bottom: 18px;
  border-bottom: 1px solid rgba(162, 220, 230, .2);
}}
.eyebrow {{
  color: #6ed7da;
  font-size: 16px;
  letter-spacing: 3px;
  font-weight: 700;
}}
h1 {{
  margin: 7px 0 0;
  color: #f6fbff;
  font-size: 34px;
  line-height: 1.15;
  font-weight: 700;
}}
.status {{
  flex: none;
  padding: 7px 12px;
  border: 1px solid rgba(255, 213, 117, .5);
  color: #ffd575;
  font-size: 15px;
  letter-spacing: 1px;
}}
.status.live {{ border-color: rgba(110, 215, 218, .5); color: #8ce9e2; }}
.content {{ padding-top: 18px; }}
.line {{
  padding: 9px 12px;
  margin: 7px 0;
  border-left: 2px solid rgba(110, 215, 218, .45);
  font-size: 19px;
  line-height: 1.45;
}}
.line.item {{ background: rgba(120, 182, 203, .1); }}
.line.rank {{ border-left-color: #ffd575; }}
.line.detail {{ color: #c5d4db; padding-top: 3px; padding-bottom: 3px; font-size: 16px; }}
.line.summary {{ color: #d5e1e6; }}
.line.section {{ margin-top: 18px; color: #8ce9e2; border: 0; padding: 0; font-weight: 700; }}
.footer {{
  margin-top: 18px;
  color: #91a8b4;
  font-size: 14px;
  letter-spacing: .3px;
}}
</style>
</head>
<body>
<div class="canvas">
  <svg class="backdrop" viewBox="0 0 1000 440" preserveAspectRatio="none" aria-hidden="true">
    <path d="M0 90 L330 0 L620 0 L420 440 L0 440 Z" fill="#123344" opacity=".42"/>
    <path d="M1000 0 L720 0 L560 440 L1000 440 Z" fill="#392a2a" opacity=".32"/>
    <path d="M0 310 L310 220 L520 440 L0 440 Z" fill="#1e5360" opacity=".2"/>
    <path d="M70 80 L920 350 M190 0 L730 440 M820 0 L360 440" stroke="#b2e9ef" stroke-width="1" opacity=".18"/>
    <path d="M0 120 L1000 40 M0 390 L1000 270" stroke="#ffd575" stroke-width="1" opacity=".2"/>
    <g fill="#dffaff" opacity=".8">
      <circle cx="82" cy="68" r="2"/><circle cx="176" cy="185" r="1.5"/>
      <circle cx="306" cy="66" r="1.5"/><circle cx="758" cy="82" r="2"/>
      <circle cx="902" cy="162" r="1.5"/><circle cx="684" cy="314" r="1.5"/>
      <circle cx="430" cy="356" r="2"/><circle cx="950" cy="392" r="1.5"/>
    </g>
  </svg>
  <div class="grid"></div>
  <section class="panel">
    <div class="head">
      <div>
        <div class="eyebrow">{escape(eyebrow)}</div>
        <h1>{escape(title)}</h1>
      </div>
      <div class="status {status_class}">{escape(status)}</div>
    </div>
    <div class="content">
      {''.join(rendered_lines)}
    </div>
    <div class="footer">{footer}</div>
  </section>
</div>
</body>
</html>"""
