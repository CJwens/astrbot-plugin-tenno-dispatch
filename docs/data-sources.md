# 数据源核验记录

核验日期：2026-11-10

## 世界状态

- 来源：WFCD / WarframeStat.us 社区 API，国际服 PC 路径 `https://api.warframestat.us/pc/{endpoint}`。
- 本插件使用：`fissures`、`sortie`、`arbitration`、`alerts`、`invasions`、`voidTrader`、`nightwave`、`events`、`steelPath`、`archonHunt`，以及 `cetusCycle`、`vallisCycle`、`cambionCycle`、`duviriCycle`。
- 官方性：非 Digital Extremes 官方 API；WFCD 的接口规格公开，但服务可用性和字段格式仍由社区维护。
- 登录：本插件不登录 Warframe，也不请求用户账号凭据。
- 缓存：成功响应缓存 60 秒；请求失败时，如有缓存，最多回退到 15 分钟内的数据，并在回复中标明缓存。
- 当前验证限制：开发执行环境访问 `api.warframestat.us` 返回 HTTP 403，因此本次无法从该环境确认线上响应和各端点字段。部署环境需实测；插件对可选字段采用容错处理。

## 每周无尽任务排行榜

- 状态：未接入。此前实验性 WarframeStat.us 候选 `https://api.warframestat.us/pc/stats/leaderboardWeekly.php` 返回 404；0.7.0 已从命令路由和默认配置中移除，避免误认为可用。
- 目标口径：游戏内 Profile > Leaderboards 中按星图无尽节点区分的全球周榜；不要与仲裁社区实测记录、warframe.market 价格排行、紫卡排行或 DE 紫卡周报混称。
- 三个 AstrBot 项目核对：
  - `moemoli/astrbot_plugin_warframe_helper` 的国际服 API 速查涵盖官方 WorldState、WarframeStat.us、Public Export 和 warframe.market；未发现调用全球无尽周榜的接口。
  - `Youzini-afk/astrbot_plugin_wfbot` 的数据源为官方 WorldState、WarframeStat.us/镜像、本地补全数据、Public Export、warframe.market、Wiki/Overframe 等；README 中的“排行”属于 Overframe 配装排行，不是游戏内节点周榜。
  - `skyti1437/Warframe-SDJK-Bot` 的“排行”实现为 warframe.market 价格排行/紫卡拍卖排行；`arbi.wf.wiki` 提供仲裁社区实测数据，DE 的 `weeklyRivens{plat}.json` 是紫卡周报。这些均不是目标榜单。
- 接口线索：SpaceNinjaServer 模拟器实现了 `GET /stats/leaderboardWeekly.php` 和 `POST /stats/leaderboardWeekly.php`，并从自身 MongoDB 查询/写入 weekly leaderboard 数据。另一个项目 XFE 的 API 覆盖清单也列出同路径，但标为 `partial`，注明上游/版本一致性未核实。因此这证明“社区兼容实现里有这个路由”，不证明 DE 的线上服务存在同路径或返回同口径的游戏全球周榜。
- 官方性：没有找到 DE 面向第三方的公开文档确认该周榜接口、请求格式、登录要求或使用限制。
- 2026-11-09 本地匿名 GET 核验（Clash `127.0.0.1:7897`）：WarframeStat.us 的 `/pc/stats/leaderboardWeekly.php`、去掉 `/pc` 的同名路径及若干其他候选均返回 HTTP 404；`api.warframe.com/cdn/leaderboardWeekly.php`、`leaderboardWeeklyJS.php` 也返回 HTTP 404。`api.warframe.com/stats/leaderboardWeekly.php` 返回 Akamai HTTP 403、空响应体；此结果不能证明路径是有效 API，也不能证明它要求登录。没有拿到榜单 JSON。
- 2026-11-10 补充匿名 GET 核验：`https://api.warframe.com/stats/leaderboardWeekly.php` 和带模拟器参数 `?field=...&before=0&after=10` 均返回 HTTP 403、空响应体；`/cdn/leaderboardWeekly.php`、`/cdn/leaderboardWeeklyJS.php` 及 `https://content.warframe.com/dynamic/leaderboardWeekly.php`、`leaderboardWeeklyJS.php` 返回 HTTP 404 HTML。未取得 JSON，无法确认 403 的原因，也不能据此确认 `stats` 路径有效。
- 2026-11-10 节点参数补测：Warframe Wiki 将水星 Apollodorus 标为 Survival / Endless，内部节点名为 `SolNode94`。分别请求 `?field=SolNode94&before=0&after=10`（模拟器路由的字段名）和 `?node=SolNode94&before=0&after=10`，DE 候选地址仍均返回 HTTP 403 空响应。该结果不能区分参数格式；`SolNode94` 是有效星图节点 ID，但它能否作为 DE 周榜接口参数仍待客户端请求或成功响应验证。
- 2026-11-27 Procmon 切榜记录（北京时间）：用户在游戏内切换周榜节点，`16:57:29.190` 至 `16:57:40.660` 期间，`Warframe.x64.exe`（PID `8636`）在同一条 TCP 连接 `localhost.sangfor.com.cn:53659 → localhost.sangfor.com.cn:12052` 上有 8 次发送及随后接收。7 次发送为 529 字节，随后收到 704 至 813 字节，间隔约 0.25 至 0.29 秒。此前 `16:45:11` 的记录也出现了向同一目标端口发送 529 字节并收到 704 字节的情况。
- 这份 CSV 记录了连接和字节数。`12052` 的接收进程、上游主机、实际请求路径和响应内容仍未确认。采集结束后查询本机连接时未发现该端口。将其保留为客户端侧线索，原始 CSV 留在本地。
- 2026-11-30 资源监视器两张截图显示，`Warframe.x64.exe`（PID `35304`）有两条 TCP 连接指向本机 `127.0.0.1:12283`，监听进程为雷神加速器 `leishenSdk.exe`（PID `24044`）。这两张截图只显示游戏到加速器的本地连接。周榜的上游主机与 URL 仍待核实，11 月 27 日的 `12052` 归属也仍待核实。
- 2026-11-30 游戏电脑的 `EE.log`（来自 `rizhi.rar`，时间为会话内经过的秒数）：第 2321 行在 `53.128` 秒记录加载 `/Lotus/Interface/Profile.swf`。三条包含 PHP 文件名的报错都早于该操作，分别是第 1277 行的 `inventory.php`、第 1415 行的 `worldState.php` 和第 1553 行的 `getShip.php`。全部 10 处 `ranking` 都出现在 `extra batches needed to avoid ... hazards` 的耗时记录中。日志未给出具体榜单、周榜请求路径或排名数据。
- 2026-11-30 回环抓包 `wf.pcapng` 第 117 帧（北京时间 `09:39:38.323`）显示，本机 TCP `17987 → 12283` 的 TLS ClientHello 指定主机名 `api.warframe.com`。可用 Wireshark 显示过滤器 `frame.number == 117` 复核。
- `09:39:39.668` 至 `09:39:49.957`，同一连接上出现 7 次 530 字节的加密发送，每次随后都有数据返回。收发模式与 11 月 27 日的切榜记录相似。缺少逐次点击时间，具体请求与节点的对应关系待确认。HTTP 路径、参数和响应内容均在 TLS 加密数据内，候选 `/stats/leaderboardWeekly.php` 仍待核实。
- 当前限制：WARFRAME Wiki 说明游戏内存在按星图无尽任务区分的周榜；可查到的公开端点资料针对活动/历史榜单，没有给出普通无尽周榜的已核实 URL。WarframeStat.us OpenAPI 规格也没有 leaderboard 路径。兼容服务的同名路由和客户端抓包线索都不能单独证明 DE 线上接口地址及返回结构。
- 失败策略：失败时提示数据暂不可用；请求使用代理配置和缓存策略。当前默认候选地址已测得 404，部署版本和配置仍需核对；不要求用户提供账号凭据。

## 相关开源项目的数据源边界

0.9.0 参考 NyxBot 的 `FissuresChangeDetector`（按 ID 识别新增裂隙）、Warframe Helper 的 `services/fissures.py`（模式与任务组合筛选）、wfbot 的裂隙分组、SDJK-Bot 的钢铁裂隙查询，以及 ZeroKingBot 的群内个人订阅。实现沿用本插件的社区 API、AstrBot KV 和会话投递。字段参考 WFCD `warframe-worldstate-parser/lib/models/Fissure.ts`。2026-11-30 开发机访问 `GET /pc/fissures` 返回 HTTP 403，本机 `127.0.0.1:7897` 未能连接，部署环境的实时查询和 QQ 推送待实测。

- `KingPrimes/ZeroKingBot`：Warframe 模块包括世界状态/任务订阅及 Warframe.market 订单、紫卡等功能；未发现游戏内无尽周榜请求。
- 2026-11-30 复核 ZeroKingBot 公开 `main`（`7cc6940`）。[问答榜 SQL](https://github.com/KingPrimes/ZeroKingBot/blob/7cc6940314eaf1b5deece0cd3e7bc10ff59b9fec/zkb-aiml/src/main/resources/mapper/IssueReplyMapper.xml#L84) 按群和成员统计前一天的 `bot_issue_reply` 条数。[战甲监听器](https://github.com/KingPrimes/ZeroKingBot/blob/7cc6940314eaf1b5deece0cd3e7bc10ff59b9fec/zkb-warframe/src/main/java/com/zkb/bot/warframe/socket/OkHttpListener.java#L38) 读取 WarframeStat.us 社区 WebSocket 的 PC 英文世界状态更新，地址当前可用性待验证。[仲裁推送](https://github.com/KingPrimes/ZeroKingBot/blob/7cc6940314eaf1b5deece0cd3e7bc10ff59b9fec/zkb-warframe/src/main/java/com/zkb/bot/warframe/utils/WarframeDataUpdateMission.java#L34) 使用本机服务生成任务图，可在群里提醒订阅者。
- `KingPrimes/NyxBot`：包含世界状态查询、任务订阅、物品/节点资料和市场相关接口；未发现游戏内无尽周榜请求。
- `astrbot_plugin_warframe_helper`：动态世界状态、物品静态数据及交易行情；未发现目标全球周榜源。
- `astrbot_plugin_wfbot`：官方/社区世界状态、Public Export、市场、Wiki/Overframe；“Overframe 排行”不是游戏内无尽任务成绩榜。
- `Warframe-SDJK-Bot`：官方世界状态、WarframeStat.us、市场、Wiki、仲裁社区数据及 DE 紫卡周报；其价格/紫卡榜也不是目标榜。
- 结论：以上五个用户提供的仓库目前均未发现已验证的目标周榜实现。项目共享部分常见数据源，但没有证据表明它们共用一套 DE 全球周榜 SDK/API。
- 另行发现的 SpaceNinjaServer 是社区模拟器，不属于上述用户提供的仓库清单；其同名路由由模拟器自身数据支撑，不作为 DE 全球周榜接入证据。

## Warframe 灰机维基

- 页面：`https://warframe.huijiwiki.com/wiki/Mainpage`
- 可参考内容：中文译名、星图节点/任务资料、版本更新记录、活动历史、攻略和 Public/Mobile Export 说明。其 API 内容页说明 Mobile Export 是 DE 官方应用及 Twitch 扩展使用的公开数据来源，并给出按语言获取索引的 `origin.warframe.com/PublicExport/index_<语言代码>.txt.lzma` 入口；这类数据适合静态物品、武器、MOD、奖励等资料，不是实时玩家排行榜。
- 排行榜线索：站内能找到历史活动榜单和旧的 `content.warframe.com/dynamic/*.php` 链接（例如活动榜、试炼榜），但没有核实出普通星图无尽任务全球周榜的当前接口。
- 使用限制：主页明确声明站内页面内容、模块数据和中英词库拒绝任何平台的应用程序、群聊 Bot、网页应用等第三方数据应用复制、使用或保存。因此本插件不应抓取或缓存灰机维基页面/模块数据；仅把它作为人工查阅和名称核对参考，实际接入优先使用 DE Public Export、官方 WorldState 或获许可的社区 API。
- 访问备注：本次自动请求主页及其 `w/api.php` 入口遇到站点 403/挑战页；搜索索引仍能看到主页和 API 内容页的公开摘要，不能把搜索摘要当作实时接口响应。

## 物品静态数据与交易价格

- 状态：本版未接入。
- 物品资料：后续可评估 WFCD `warframe-items` 仓库；该仓库不是排行榜接口。
- WM 价格：0.7.0 接入只读在线订单查询，调用官方文档的 `GET /v2/orders/item/{slug}/top`，首版要求用户提供页面 slug；不需要游戏账号凭据。插件发送识别性 User-Agent，按规则控制请求间隔并缓存结果。2026-11-10 对 `wukong_prime_set` 做单次匿名 PC 请求，返回 HTTP 200，含 `data.sell`、`data.buy` 和嵌套 `user` 字段，与格式器预期匹配。当前不做中文名称搜索和非 PC 平台选择；不能把市场价格当成游戏内排行榜。
