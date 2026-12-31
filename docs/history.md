# 实验与维护历史

> 截至 2026-11-10 的归档记录，保留原进度文档的总览表、实验过程、旧决定与当时的待办，供追溯；不作为当前规则或活跃待办清单继续维护。当前状态与唯一待办入口见 [STATUS.md](../STATUS.md)，现行协议见 [设计](design.md)，硬约束见 [AGENTS.md](../AGENTS.md)。下文“当前”“下一步”“待用户定”等均指记录当时，后文可能推翻前文；历史拒答重问不授权现在重试。

**总结论**：`results/summary-round1.md`（完整研究报告索引见 `docs/research.md`）。一句话：下得臭主要是想得不够深、判断错，不是看不清棋盘，也不是思考接不上；调高思考深度最管用，提示技巧作用有限。以下先列全局总览表与棋力定位定稿结论，再按时间倒序记录近期工程维护与各批实验详情。

## 当前总览：opus 对 astra 整盘（新协议、带理由）

只算 `--protocol real` 且着法前写理由的对局；理由「简短」与「不修饰」不当变量、合并（见「已拍板」）。都从标准初始局面开始、互换先后，只看方向。先后手写 opus 执先 / 执后的胜局。大失误：国际象棋按 lichess 口径（胜率掉 ≥15 点），中国象棋按厘兵口径（亏 ≥250、只数未分胜负的步，括号里是件数）。每步平均亏损单位厘兵、按步数加权。花费是 opus 那方的标价合计（订阅不另收），astra 走 codex 没有美元数。

| 对阵 | 棋种 | 局数 | 比分 opus:astra（opus 执先 / 执后胜） | 每步平均亏损 opus / astra | 大失误 opus / astra | opus 花费 | `runs/` 目录前缀 | 结论文档 |
|---|---|---|---|---|---|---|---|---|
| opus xhigh 对 astra xhigh | 国际象棋 | 6 | 2:4（白 2/3、黑 0/3） | 61.0 / 55.0 | 23 / 19 | $26.51 | `g2-c-*` | `results/game-opus-vs-astra-1.md` |
| opus xhigh 对 astra xhigh | 中国象棋 | 4 | 4:0（红 2/2、黑 2/2） | 134.5 / 177.7 | 15 / 21（7 / 12） | $12.68 | `g3-x-*`, `g4-x-*` | `results/game-opus-vs-astra-xq-1.md` |
| opus xhigh 对 astra max | 国际象棋 | 4 | 2:2（白 1/2、黑 1/2） | 35.7 / 37.1 | 6 / 6 | $12.49 | `g3-c-max-*`, `g5-c-max-*` | `results/game-opus-vs-astra-max-1.md` |
| opus xhigh 对 astra max | 中国象棋 | 4 | 2:2（红 1/2、黑 1/2） | 66.7 / 71.9 | 9 / 13（7 / 13） | $24.62 | `g5-x-max-*` | `results/game-opus-vs-astra-max-xq-1.md` |
| **opus max 对 astra max（巅峰对决）** | 国际象棋 | 4 | 3:1（白 1/2、黑 2/2） | 47.0 / 58.0 | 12 / 16 | $42.87 | `g7-c-*` | `results/game-opus-max-vs-astra-max-1.md` |
| **opus max 对 astra max（巅峰对决）** | 中国象棋 | 4 | 4:0（红 2/2、黑 2/2） | 54.8 / 86.3 | 3 / 12（3 / 11） | $48.48 | `g7-x-*` | `results/game-opus-max-vs-astra-max-1.md` |
| opus xhigh 不带思考 对 astra xhigh（研究用） | 国际象棋 | 4 | 3:1（白 2/2、黑 1/2） | 42.4 / 52.4 | 10 / 11 | $19.36 | `g6-c-*` | `results/game-opus-drop-vs-astra-1.md` |
| opus xhigh 不带思考 对 astra xhigh（研究用） | 中国象棋 | 4 | 4:0（红 2/2、黑 2/2） | 54.6 / 75.9 | 9 / 17（7 / 16） | $36.32 | `g6-x-*` | `results/game-opus-drop-vs-astra-1.md` |

- 34 盘全部将死、无和棋；0 判负、0 工具调用。国际象棋 xhigh 六盘里最早两盘非法上限还是一手 4 次，六盘都没用到第 3 次，不影响。
- 同盘两方的亏损会跟着对局走势一起升降（换 astra max、opus 不带思考时，没改设置的那方也一起变好），比两家看同盘的相对差距，别拿不同批次的绝对数直接比。
- 不带思考这两行只作研究结论，不改默认（见「已拍板」公平原则）；它和其他四行的差别是 opus 一方的设置，不是公平对局。
- opus vs sol 首局（`g1-c-opus-sol`、`g1-x-opus-sol`，每种棋 1 盘）没写理由，不进这张表。

## opus max 棋力定位（对引擎，2026-10-01 至 10-03，已完成）

方案 `plan-opus-max-rating.md`，结论 `results/opus-max-rating.md`（对局入库在 `runs/zc/*` 与 `runs/zx/*`）。opus `--effort max`、现行真实棋手协议（整盘一个会话带思考、理由「不修饰」），随机开局按种子两色，200 个半回合上限；对手只用引擎，刻度由引擎互下标定。

- **国际象棋（30 盘，定稿，`runs/zc/`）**：按 lichess 上官方 Maia 机器人的实测分做锚。按规则计分，在 Maia-1900 之上约 +281 刻度分（95% 173–392），和 Stockfish 限强 2100 档相当，折超快棋约 1910、快棋约 2020；8 盘满 200 个半回合判和时 opus 全都落后，把其中落后 ≥3 个兵的 7 盘改判负，是 +189（66–313），折超快棋约 1800、快棋约 1920。真值多半在两者之间：lichess 超快棋排前约 15%–23%、快棋前 5%–10%，粗折 FIDE 约 1750–1840。opus 标价 $649.58。按 10-04 定的新规则（到上限按引擎评分判）事后回看，8 盘里 7 盘判负、1 盘（落后 294 厘兵）判和，和改判版逐盘相同：单一估计约超快棋 1800、快棋 1920（刻度 +189），落在范围低的那头（`results/opus-max-rating.md`「按新规则回看」）。
- **旧的「xhigh ≈ lichess 1900 ≈ 前 12–15%」作废**：锚错了，Maia-1900 在 lichess 对真人实测只有超快棋约 1610；`results/rating-reference.md` 已更正。
- **中国象棋（37 盘，定稿，`runs/zx/`）**：在 Fairy-Stockfish 限节点阶梯上约 +121（nodes=100 为 0，95% +1 到 +236），比 nodes=100 强、和 nodes=300（+82）相当或略强、明显弱于 nodes=1000。对 nodes=30 得分反而最低（44%），是 opus 自己那几盘大失误多，按盘少的噪声看。没有满 200 个半回合的盘。不给人类段位（用户 10-02、10-04 定，见「已拍板」）。
- 被安全防护拦 5 次（国际象棋 3、中国象棋 2，最后一次 10-02 18:31），当时按 10-02 约定重问续下、正常计入（历史事实；现行规则已改为一次即停）；警戒没触发。opus 标价合计 $1,477.09（国际象棋 $649.58、中国象棋 $827.51，不含冒烟）。

## 外部 Responses 执行器、JSON 结构化输出改造与 Astra 6.3 max 输出格式 A/B 对照（2026-12-31，已完成）

- **基础通道与结构化输出改造（`34ecbdb`、`2947f1a`）**：
  - 仓内 `llm-chat` 与 `agi_chess` 新增显式独立后端 `responses:<完整模型名>` 与环境变量 `LLM_CHAT_RESPONSES_EXECUTABLE`，按协议中立的 JSON stdin/stdout v1 契约（`call` / `inspect_session` / `preflight`）对接外部无状态零工具 Responses 执行器（不接管亦不静默回退 `codex:`），支持跨轮 `all_turns` 加密思考延续、`--drop-thinking on|off`、归入 `FAIL_CLOSED_KINDS`（0 自动重发、预生成持久化会话与 `expected_turn`、固化 `responses_executor_sha256`、`circuit_open` 熔断安全暂停退出码 3）及基于 `inspect_session` 纯本地只读核验的有限 `resume --retry-uncertain`。
  - 在 `--protocol real` 下新增 `--output-format {text,json,json-schema}`（默认暂维持 `text`，单方覆盖复用 `--w`/`--b output_format=...`，`batch run` 同步支持 `--output-format` / `--set output_format=...`）：4 组全键必填对象固定 `reason → note → move` 键序，共享 `memory.parse_json_reply` 严格校验与棋种整串 `parse_strict`；`json` 跨全部后端对称（允许剥离唯一外层围栏并记录 `attempt.fenced`），`json-schema` 首版仅限原生零工具 `responses:` 后端（严拒围栏，违规即按 `fenced_json_schema` 通道契约异常停盘核查；经零费用桩实测淘汰须放开 `finish` 工具的 `agy -p --json-schema` 与强插 `StructuredOutput` 工具的 `claude -p --json-schema`）。全量验证通过：Python 单测 **472 项通过（0 跳过）**、阅读器 **146 项通过（0 跳过）**、两批题库校验全过。
- **4 盘国际象棋同模型对称 A/B 实测（`runs/20261231-ab-astra63-max-chess-{s1-w,s1-b,s2-w,s2-b}`）**：
  - 同模型同深度同通道（`responses:gpt-6.3-astra` `max`、`--lang en`、`plain`、连续 `session`、2 组 `random:8` 种子换边共 4 盘，3 盘将死、G2 满 200 半回合单车对单王 `+406 cp` 按规判和），唯一主动自变量为 `json-schema` 对 `text`。剔除前 8 半回合开局后（落定步 `240` 对 `238`）：`json-schema` **`3.5:0.5`** 胜出（白 `2.0/2`、黑 `1.5/2`；加权全盘 ACPL **`21.4 / 33.2`**，未定 **`22.6 / 36.2`**，`>30` 未定 **`24.1 / 43.7`**，`avg_wp_loss` `1.32% / 2.03%`，`played_best` `55.4% / 47.5%`，Lichess `B/M/I` `4/4/8` 对 `5/9/14`），四盘三种 ACPL（全盘/未定/`>30` 未定）均更低（G4 全盘 `played_best` 为 `46.2%` 对 `47.7%`），未观察到严格 JSON 导致棋力降智；本批 `json-schema` 侧 240 次调用未观察到行尾尾噪，同通道 `text` 侧为 `11/238`（含 G2 ply 107 溢出 `66,934` 字符并泄漏角色标签/伪造下一轮 `user` 提示），脱离 Codex CLI 后仍复现，说明客户端封装并非异常出现的必要条件。
  - 核查 8 段底层 Responses 持久化会话：共 478 轮取得回复的调用（另有 G4 ply 116 的 1 次 TLS `SSLError` 断流失败，共 479 条 `call_started`）均持久化了 `encrypted_content` 加密思考输出项（`1,179/1,179` 条 `reasoning` 项），未发现工具调用或拒答项、无上下文压缩；G4 断流经 `fail_closed`（`call_fail.ply=116`、`pause.ply=115`）与 `inspect_session` 核验后通过 1 次 `--retry-uncertain` 零污染恢复（缓存零穿透）。双边缓存命中 `97.51% / 97.38%`（`>=4,096` 轮均 `100.0%`），参照 `6.2` 标价合计 `$9.10 / $11.43`。
  - 4 盘棋谱与分析已同步入库并登记于探索/对照折叠区，至此全仓累计 **123 个入库目录（120 个正式目录 + 3 个未完探索局目录）/ 220 盘 `game.pgn`（217 盘正式完赛 + 3 盘未完探索）/ 219 份引擎分析（216 正式 + 3 未完）/ 41 篇报告 / 17 组对称番棋主榜 + 12 组探索/对照折叠区**。小样本只看方向，中象与 Prompt-`json` 对照及是否切换默认格式待后续拍板；详见 `results/ab-astra63-max-json-schema-vs-text-chess-20261231.md`。

## Neon xhigh 对 Astra 6.3 max 国际象棋复测、新版假说检验与尾噪实录（2026-12-31，已完成）

- 为实证检验同日凌晨 `Neon xhigh` 对 `Opus 5.6 xhigh` `3.5:0.5`（ACPL `25.0`）后引发的「Neon 是否已切换新版 / A/B 升级」假说，于 2026-12-31 午后在完全相同的默认协议（`--protocol real`、`--lang en`、独立连续 `session`、`plain` 客观第三人称短评、标准初始局面）下，以升级后的 `agy 1.6.7`（`agy:gemini-4-neon`，`xhigh`）与 `codex-cli 0.180.0`（`codex:gpt-6.3-astra`，`max`）并发完成 **4 盘**对称先后手国际象棋复测（`runs/neon-xhigh-vs-astra63-max-20261231-{1..4}`，4 盘全部规则将死完赛）。赛前完成 `codex-cli 0.180.0` 本地 HTTP 桩抓包零工具核验与 `agy 1.6.7` 2 半回合 `medium` 真模型冒烟；赛后全量审计全部 8 段底层会话（4 份 `agy` `transcript_full.jsonl` + 4 份 `codex` `rollout-*.jsonl` + 4 份 `game.jsonl`），确认 **0 工具调用/尝试、0 安全过滤或拒答、0 上下文自动压缩、0 `call_fail` 停盘**。
- **比分与质量复现 12-17 基线**：`Neon xhigh` **`1:3`** 负于 `Astra 6.3 max`（白 0/2、黑 1/2；加权全盘 ACPL **35.2 / 25.1**，未分胜负 **44.0 / 31.5**，第 16 手起未定 **64.6 / 47.5**，`avg_wp_loss` **2.02% / 1.55%**，`played_best` **56.1% / 56.9%**，Lichess `B/M/I` **6/8/10 对 3/6/10**）；与 12-17 同对手干净 4 盘（G2–G5，`0.5:3.5`）合并 8 盘参照为 **`1.5:6.5`**（ACPL `34.8 / 25.3`，`avg_wp_loss` `1.91% / 1.44%`，`best%` `55.3% / 58.4%`，Lichess `10/13/22` 对 `6/7/20`）。
- **假说检验与单局高方差**：回到同一对手后，`Neon` 在 ACPL（`35.2` vs 12-17 `34.4`）、`avg_wp_loss`（`2.02%` vs `1.82%`）、`best%`（`56.1%` vs `54.5%`）、每步思考刻度（`3,983.0` vs `3,968.8`）、底层标识（`gemini-4-neon-xhigh`）与评注风格（`2.09` 句、`3.14` chars/tok）上全部复现基线，**不支持「Neon 已全量升级为新一代」的假说**；同时记录其极端单局方差——G4 执黑轰出 **`7.4` ACPL / `avg_wp_loss 0.36%` / `0/0/0` / `>30 best% 82.1%` / `24...Rxa3!!`（`22,317` token 深思弃半子名局）**，同期并发的 G3 却仅用 `658` token 走出 `22...Qc3+??` 径直送后给 `b2` 白王吃。
- **`Astra 6.3 max` 行尾乱码尾噪与缓存费用**：从原始 `game.jsonl` 精确记录 `Astra 6.3 max` 200 次调用中的 **10 次行尾乱码/控制符尾噪**（G3 6 次 + G2 4 次，另 G4 2 次英文口语尾缀；含 G3 ply 25 `f1c4b? ` 与 ply 61 `f6e5q? ` 紧贴坐标撞入 `[qrbn]` 触发非法重答，及 ply 35 爆发 `423` 个 `U+FFFD`，均未污染公开 PGN），关联 12-30 `opus56-max-vs-astra63-max-20261230-2` 的 23k 重复 `g1` 循环，指出文本行尾 EOS 退化与推进 JSON 结构化输出的关联。双边思考刻度维持约 `5.8:1`（`3,983.0` vs `683.8`），缓存命中率 `95.33%`（`>=4,096` `171/178`）/ `96.18%`（`180/180`），Neon API 折算合计 `$18.79`（场均 `$4.70`，订阅池 `$6.26`）、Astra 参照 `6.2` 标价合计 `$9.16`（场均 `$2.29`）。4 盘正式棋谱与引擎分析同步入库，至此全仓累计 **119 个入库目录（116 个正式目录 + 3 个未完探索局目录）/ 216 盘 `game.pgn`（213 盘正式完赛 + 3 盘未完探索）/ 215 份引擎分析（212 正式 + 3 未完）/ 40 篇报告 / 17 组对称番棋主榜 + 11 组探索/对照折叠区**。详见 `results/neon-xhigh-vs-astra63-max-chess-20261231.md`。

## Neon xhigh 对 Opus 5.6 xhigh 国际象棋对称评测与 Opus 5.6 max 探索归档（2026-12-31，已完成）

- 在 `--protocol real`、`--lang en`、独立连续 `session`、`plain` 客观第三人称短评与标准初始局面下，完成 `agy:gemini-4-neon`（`xhigh`，`agy 1.6.6` ACP 零工具隔离）对 `claude:opus`（服务端解析 `claude-opus-5-6`，`xhigh`，经仓内 `llm-chat` 的 `LLM_CHAT_CLAUDE_EXECUTABLE` 外部执行器接口走 Anthropic 订阅通道）共 **4 盘**国际象棋对称先后手完整对局（`runs/neon-xhigh-vs-opus56-xhigh-20261231-{1..4}`，3 盘将死、G1 154 半回合“疯车”三次重复判和；全部 8 段底层会话审计 **0 工具、0 拒答、0 上下文压缩**）：
  - `Neon xhigh` **`3.5:0.5`** 胜 `Opus 5.6 xhigh`（白 1.5/2、黑 2/2；加权全盘 ACPL **25.0 / 37.3**，未分胜负 **26.2 / 38.6**，第 16 手起未定 **34.5 / 51.7**，`avg_wp_loss` **1.77 / 2.35**，Lichess 大失误 / 失误 / 不精确 **5/4/6 对 10/4/10**；G3 Neon 执黑 `7.6` ACPL 零失误、Opus 思考 `29,216` token 走 `31.Rd8??` 步入两步将杀；G1 Neon 在 `+622` 胜势下仅思考 `458` token 急走 `62.a8=Q??` 送入疯车逼和）。
  - 思考分布对比鲜明：`Neon` 均值 `3,649.7` / 中位 `1,901.0`（`1.92×` 平坦分布）、`Opus 5.6` 均值 `2,343.3` / 中位 `452.5`（`5.18×` 高集中度，7/10 大失误出于 2.5k–29k 长考）；双边缓存命中 `93.98% / 95.76%`，Neon 官方 API 折算合计 `$19.97`（场均 `$4.99`，订阅池 `$6.66`）、Opus 标价 `$18.06`（场均 `$4.51`）。报告并客观核验了「Neon 疑似新版/A/B 升级」假说（ACPL 三批下行但模型标识、思考刻度与评注风格无结构突变，叠加开局重合与对手失误放大，4 盘小样本不足以断言升级）。4 盘正式棋谱与分析已同步入库。详见 `results/neon-xhigh-vs-opus56-xhigh-chess-20261231.md`。
- 同期于 12-30 至 12-31 探索的 **3 盘未完 `Opus 5.6 max` 国际象棋局**（`runs/opus56-max-vs-astra63-max-20261230-{1,2}` 与 `runs/neon-xhigh-vs-opus56-max-20261231-1`）共完成 90 个 Opus 落定步即耗 `1,458,281` 思考 token（均值 `16,203.1`、峰 `153,098`）、`$42.51` 标价与 `222.6` 分钟推理：对 `Astra 6.3` 第 2 局录得白方 `Astra 6.3 max` 第 31 半回合（`16.O-O`）`23,110` 字符重复 `g1` 循环（`11,488` 次、`478.0s`；公开 PGN 仅保留短评与用量，不写重复原文）；对 `Neon` 局录得 Opus ply 28 单步 `153,098` 思考 token（`22.1` 分钟、`in=8` 内部续写，并打穿对手隐式缓存）及 ply 32 连跑 2 轮 `128k` 输出（约 `256k` 思考、`37.1` 分钟）撞穿 5 小时订阅上限触发 `fail_closed` 锁盘。基于单步长考与 5 小时窗口严重冲突，暂缓 `Opus 5.6 max` 正式评测；同时为便于完整留证与交互回放，随批升级导出与阅读器未完局契约（新增 `agi_chess export --unfinished-reason` 在不改 `game.jsonl` 前提下显式导出 `Result "*"` 与停盘原因、默认仍拒导未完局；阅读器末步新增中性灰 `#banner.unfinished` 与 `#s-note` 停盘原因、Eval Bar 保留真实非终局评分，目录与总览榜「探索/对照」折叠区独立标注且不计正式比分），3 盘均已完成 Stockfish 19 深度 18 引擎复盘（盘 1 Opus `52.4` / Astra `58.5`，Lichess `5/3/2` vs `5/5/2`，停盘白优 `+371 cp` / `79.7%`；盘 2 Astra `17.6` [`0/0/1`] / Opus `38.4` [`1/0/1`]，停盘白优 `+593 cp` / `89.9%`；盘 3 Neon `14.6` [`0/0/1`] / Opus `13.2` [`0/0/1`]，停盘白视角 `-61 cp` / `44.4%`）并作为**未完探索局**入库上线在线阅读器（仍**不计入** 209 盘正式完赛与 16 组对称番棋主榜）。至此全仓累计 **115 个入库目录（112 个正式目录 + 3 个未完探索局目录）/ 212 盘 `game.pgn`（209 盘正式完赛 + 3 盘未完探索）/ 211 份引擎分析（208 正式 + 3 未完）/ 39 篇报告 / 16 组对称番棋主榜 + 11 组探索/对照折叠区**。完整数据与直达链接收于上述报告第六节。

## Opus 5.6 xhigh 对 Astra 6.3 max 双棋种对称评测与预算/限流加固（2026-12-30，已完成）

- 在 `--protocol real`、`--lang en`、独立连续 `session`、`plain` 客观第三人称短评与标准初始局面下，完成 `claude:opus`（服务端解析 `claude-opus-5-6`，`xhigh`，经仓内 `llm-chat` Claude CLI / 外部执行器接口走 Anthropic 订阅通道）对 `codex:gpt-6.3-astra`（`max`，`codex-cli 0.180.0`）双棋种共 **8 盘**对称先后手完整对局（全部按规则完赛；全部 16 段底层会话审计 **0 工具、0 拒答、0 上下文压缩**）：
  - **国际象棋 4 盘**（`runs/opus56-xhigh-vs-astra63-max-20261230-{1..4}`）：`Opus 5.6 xhigh` **`2.5:1.5`** 胜 `Astra 6.3 max`（执白 0.5/2、执黑 2/2；3 盘将死、G1 187 半回合三次重复判和）；加权全盘 ACPL **18.9 / 21.8**，第 16 手起未定 **25.5 / 28.0**，Lichess 大失误 / 失误 / 不精确 **5/5/6 对 5/0/8**（G2 Astra 6.3 `16.1` ACPL 零失误、G3 Opus 5.6 `6.4` ACPL 零瑕疵）；每步思考均值 `1,647.9` vs `496.7`（约 3.3:1），双边缓存命中 `97.37% / 97.00%`，Opus 标价合计 `$18.12`（场均 `$4.53`）。详见 `results/opus56-xhigh-vs-astra63-max-chess-20261230.md`。
  - **中国象棋 4 盘**（`runs/opus56-xhigh-vs-astra63-max-xq-20261230-{1..4}`，默认 `pieces` 子力清单）：`Opus 5.6 xhigh` **`4:0`** 完胜 `Astra 6.3 max`（红 2/2、黑 2/2，全部将死）；加权全盘 ACPL **31.2 / 64.0**，未分胜负 **34.2 / 78.3**，第 16 手起未定 **45.9 / 133.2**，大失误 **2（2 件）/ 10（7 件）**，Opus 0 非法 vs Astra 4 非法（G2、G4 Opus 均 0 大失误，G4 执黑 ACPL `12.5`）；每步思考均值 `2,795.1` vs `960.6`（较国象均升 ~1.7–1.9 倍），双边缓存命中 `92.72% / 93.46%`，Opus 标价合计 `$11.15`（场均 `$2.79`）。详见 `results/opus56-xhigh-vs-astra63-max-xq-20261230.md`。
- 随批合入基础设施加固（`19b2f73`，经 3 轮跨家族独立只读冷审通过）：新增主动单盘/批次预算软上限（`--budget-usd` / `--game-budget-usd`，按单次运行增量费用在半回合边界安全暂停、不写入持久化 `config.argv`/`batch.json`）、基于 `fcntl.flock`（`.run.lock`）的并发防重入文件锁，以及外部 Claude 执行器在严格确定性零产出（0 token / 0 费用变化 / 严格匹配纯诊断 429 文本）限流下发结构化 `LLM_CHAT_ERROR`、记录 `call_limit` 并支持 `--on-limit wait|pause` 重发原提示续跑，同时维持工具/拒答/不确定异常一律 `fail_closed`；全量 Python 单测扩充至 **413 项通过（0 跳过）**，阅读器全套 130 项（0 跳过）与 205 盘静态目录索引同步更新入库。

## Neon xhigh 对 Astra 6.3 max 国际象棋对称评测与通道加固（2026-12-17，已完成）

- 在 `--protocol real`、`--lang en`、独立连续 `session`、`plain` 客观第三人称短评与标准初始局面下，完成 `agy:gemini-4-neon`（`xhigh`，`agy 1.5.32`）对 `codex:gpt-6.3-astra`（`max`，`codex-cli 0.178.0`）共 **5 盘**国际象棋完整对局（4 盘将死、1 盘子力不足判和；开赛前经 ACP 零工具握手与本地 HTTP 桩核验，赛后 10 段底层会话全量审计 **0 工具、0 拒答、0 上下文压缩**）。因第 1 盘第 36 半回合出现 `codex` 流假死并触发旧版 `call_fail` 30s 自动重发导致上下文混入 `<turn_aborted>`，将 G1 单独归档（`0:1`，ACPL 37.3 / 8.8），以干净对称 4 盘（G2–G5）为主榜：**`Neon xhigh` `0.5:3.5` `Astra 6.3 max`**（Neon 执白 0.5/2、执黑 0/2；加权 ACPL 34.4 / 25.4，第 16 手起未定 49.5 / 33.4，Lichess 大失误 4 / 3，三盘胜局 Astra 6.3 均 0 大失误 0 失误）。
- 思考量保持约 5:1 跨家族刻度（`Neon` 均值 `3,968.8` vs `Astra 6.3` `805.9`）；`Neon` 隐式缓存命中率由 11-19 的 `59.45%` 跃升至 **`95.63%`**（`>=4k` 轮次 `99.0%`），场均官方 API 折算由 `$14.86` 降至 **`$5.66`**（订阅抵扣 `$1.89`），`Astra 6.3 max` 命中率 `96.77%`（参照 `6.2` 标价场均 `$3.27`）。详见 `results/neon-vs-astra63-chess-20261217.md`，5 盘公开棋谱与引擎复盘已入库 `runs/`。
- 随批根治两项基础设施隐患并合入 `main`（均经独立只读冷审）：`55d7ab0` 修复 `agi_chess/chess_.py` `_UCI` 升变正则跨空白误吃尾词首字母（消除 G5 ply 32 与全仓累计 3 次 `no_promo` 误判）；`a267d50` 将 `codex` 整盘会话升级为全量 `fail_closed`（0 自动重发含空回复、发送前 `call_started` 审计、超时保留输出并优先检查工具/拒答、固定 `RUST_LOG="warn"`、有限 `resume --retry-uncertain` 严拒 `<turn_aborted>` 与外层超时、`preflight()` 路由一致校验），全量 Python 单元测试 **381 项通过（0 跳过）** 并完成 2 半回合 `medium` 真模型冒烟验证。

## Neon、Carbon 与 Astra 6.2 国际象棋对称评测、计费折算与隐式缓存溯源（2026-11-19，已完成）

- 在 `--protocol real`、`--lang en`、独立连续 `session`、`plain` 短评与标准初始局面下完成 13 盘国际象棋对局（首轮 3 盘串行/探路，随后 10 盘并发补齐对称四盘；`agy 1.5.12` 与 `codex-cli 0.167.2` 零工具桩核验通过）：`Neon xhigh` 对 `Carbon high` **4:0**（ACPL 35.1 / 46.4，大失误 8 / 13）、`Neon xhigh` 对 `Astra 6.2 max` **2:2**（各取执白 2 胜，ACPL 40.8 / 41.0，大失误 9 / 9）、`Carbon high` 对 `Astra 6.2 max` **1:3**（ACPL 45.1 / 35.8，大失误 14 / 8），另首轮 `Carbon high` 对 `Astra 6.2 xhigh` 单盘白胜（ACPL 22.5 / 47.1）。全部 13 盘规则将死完赛，26 段棋手会话 0 工具、0 拒答、0 上下文压缩。
- 沉淀官方 API 与 Antigravity 同池五模型折算单价表（`Neon` 订阅抵扣 `$1/$0.05/$5` 为 API `$3/$0.15/$15` 的 1/3、同池 `Carbon` 的 2 倍可用量；13 盘 API 合计 `$177.56`、Gemini 池抵扣合计 `$71.92`），并通过首局跨轮跳格命中数学实锤 `Neon` 隐式缓存低命中（8 盘按 token 59.45% vs `Carbon` 92.64%）系服务端多副本无会话粘性路由所致。详见 `results/neon-carbon-astra-chess-20261119.md`，全部 13 盘公开棋谱与引擎复盘已入库 `runs/`。

## 英文默认提示词切换与 Opus 防思维链误拦实测（2026-11-15）

- 起因：仓库已公开，需将整盘协议默认提示词改为英文以便外部用户直接使用，同时保留旧中文提示开关；此外 2026-11-14 `Carbon High` 对 `agy Opus 5.5 High` 八盘对弈中 Opus 侧触发了 14 次上游安全过滤（`blocked by content safety filters`，12 次集中在第 2 局第 78 半回合后），需在后续直连 Claude 官方订阅跑 `xhigh` / `max` 前查清根因并消除隐患。
- 实施与实测（详见 `results/english-prompts-filter-mitigation-20261115.md`）：
  - **首次即停熔断补齐**：在 `.agents/skills/llm-chat/scripts/agy_core.py`（`REFUSAL_MARKS`）与 `agi_chess/claude_cli.py`（`refusal_text`）同步补齐 `blocked by content safety filters` 识别，避免内联过滤重试提示混入连续会话历史引发雪崩；同步修订 `AGENTS.md` 中 `llm-chat` 由全局迁入项目专用后的表述。
  - **默认英文提示词与 `--lang en|zh` 开关**：`agi_chess/{memory,xiangqi,chess_,runner,cli,batch}.py` 新增 `--lang en|zh`（`--protocol real` 下默认 `en`，传 `--lang zh` 或读取无 `lang` 字段的旧 `config` 时逐字节保留原中文提示；中国象棋 `lang=en` 下对方上一步与历史着法统一用纯 ICCS 坐标，导出 `game.pgn` 与 `viewer/` 保持 100% 兼容）。
  - **两阶段共 147 次真实调用验证**：在 `agy:claude-opus-5-5`（`high`）上先跑 $4 \times 10 = 40$ 次复杂中局单步对照（均 0 过滤），证实直译原中文 `plain` 到英文仍有 100% 第一人称逐格验算与 90% 排除列表，而将 `ANSWER_LEAD_EN['plain']` 设为 1–3 句客观第三人称局面短评、收紧 `off` 为无附加说明的单行 `Move:` 后，第一人称独白与半句自我更正降至 0%（篇幅折合 80–125 汉字，与既有棋谱中 Carbon、Argon 不限长时的 92–128 字/1–2 句自然水位对齐）；再在落定的 `--lang en` 提示词下跑 4 盘连续 `session` 实盘（共 107 次调用，含 `plain` 105 次、`off` 2 次，最长 80 半回合、单步缓存读 10.9 万 token），落定方案合计 117 次调用（及全部 147 次实测）在 `game.jsonl` 与底层 `agy` transcript 均 **0 次安全过滤或拒答**、105 次 `plain` 连续回合 **0% 自我更正、0% 列表枚举**，两盘中象长局合计 69 步零大失误（ACPL 26.0 / 55.0）。
- 验证：全量 Python 单元测试 **373 项通过（0 跳过）**，两批题库校验通过，阅读器测试 **90 项**通过。

## 仓内 llm-chat 切至 agy acp 与批次续跑预检修复（2026-11-13）

- 起因：`agy` 1.5.8 移除旧 `--input-format stream-json` / `--print-timeout` / `--conversation` 参数，改走 `agy acp`（stdio JSON-RPC 2.0），且原生读文件工具改为 `read_file(Path=...)`；此前 `llm-chat` 对纯文本对弈会话也默认写入 `tools: [view_file]`，另发现 `agi_chess/batch.py` 整批续跑未完盘预检漏传 `sessions_dir=ctx.get('chat_sessions')` 与旧盘迁移。
- 实施：在 `agy` 1.5.8 `acp` 最小实测确认 token 口径、工具门禁与跨进程 `session/resume` 后，升级仓内 `.agents/skills/llm-chat/scripts/{agy_core.py,llm_chat.py}`：改用精简 `agy acp --agent llm-chat-session` 客户端（不传 `--dangerously-skip-permissions` 或 `--sandbox`，显式 `mcpServers: []`，基于 `selectors.DefaultSelector` + `EINTR` 续写的受超时保护非阻塞 `stdin` 写入并在 `signals_ignored` 内先停进程组再关管道）；建立三层工具门禁——纯文本新会话默认写 `tools: []`（历史旧会话无 `--attach` 续跑时重写本地 agent 文件为 `tools: []`），仅首轮 `--attach` 或 `--allow-attach` 才授予 `read_file` 并核查用户全局权限与附件 `realpath` + `os.path.samefile`；收到 `session/request_permission` 时仅匹配非空明确拒绝 `kind`（缺失或仅允许项则回 `cancelled` 并立即杀子进程组）抛 `source=denied`，其余预设外流事件（除无害内部 `manage_task` / `finish`）事后审计抛 `source=tool`，与 `agi_chess/claude_cli.py` 工具锁联动；超时与 EOF 归类前先纯审计排空未消费队列事件，显式拦截 `stopReason=refusal`（`source=refusal`）并在超时、EOF、RPC 错误与非 `end_turn` 分支前置保留流式拒答（含长正文中段命中片段）/ `FILTER_NOTICE` 证据（与 `claude_cli.refusal_text` 结构化 `LLM_CHAT_ERROR` 双保险联动，零重试锁盘）；将 `cancelled`、`max_turn_requests` 与流/结果正文矛盾（`protocol`）移出可重试的 `status` 分类，收紧 `--accept-recovered` 要求完整非空 `result.response`、严拒流式残片；按 ACP `configOptions` 匹配 `model` 与 `thought_level`，兼容带档位尾缀型号及固定档位型号（如 `gpt-oss-120b-medium` + `--effort medium`）；将 ACP `inputTokens + (cachedReadTokens or 0)` 写入 `LLM_CHAT_META.input_tokens`，同时完整映射 `cachedReadTokens` / `cachedWriteTokens`（缺失保留 `null`），与 `agi_chess/chat.py` 及 `records._known` 严格对齐；保留 `AGY_OWN_ENV` 白名单透传并将 `agy_core.redact()` 合入 `llm_chat.sanitize()`，移除死回退路径。同步修复 `agi_chess/batch.py` 与 `cli.py`：锁前只读预检按逐 SID 本地优先/全局回退与锁后防倒退覆盖的 `cli.migrate_sessions(ctx)` 对齐，获批次锁并通过 `check_meta` 后再执行迁移与 `--sessions-dir` 传递。
- 验证：Python 全量单元测试 **367 项通过（0 跳过）**，两批题库校验通过，阅读器测试 **90 项通过**；`llm_chat.py` 对 `agy/gemini-3.8-flash --effort medium` 完成极简真机冒烟（2 轮零工具文本续接 + 1 次 16×16 纯色 PNG `--attach` 读取，临时目录已清理）。

## agy 认证方式交给 agy 自己（2026-11-12）

- 起因：box 上 agy 设成 `modelProvider: "gemini"`（API key 模式）后，llm-chat 的环境白名单剥掉 `GEMINI_API_KEY`，agy 报 key 未设；Carbon 只能靠本地 LOCAL ONLY 补丁（`LLM_CHAT_AGY_API_KEY=1` 放行 key、`LLM_CHAT_AGY_SETTINGS` 传 `--settings` 注册自定义模型）跑。用户认为认证方式与本仓库无关，仓库不应为此写特殊处理。
- 实施：agy 子进程的白名单除原有基础变量外，原样放行 agy 自身的配置变量（`GEMINI_API_KEY`、`GOOGLE_GEMINI_BASE_URL`、`GOOGLE_APPLICATION_CREDENTIALS`、`GOOGLE_CLOUD_PROJECT`、`GOOGLE_CLOUD_LOCATION`、`CLOUDSDK_CONFIG`、`AGY_*`、`ANTIGRAVITY_*`），用哪种登录由 agy 的 `settings.json` 决定；不加开关、不加 `--settings`（自定义模型写进 agy 自己的 settings）。claude / codex 的白名单不变，其他厂商密钥和仓库 token 仍不传给 agy。agy 报错文本里，名字含 KEY/TOKEN/SECRET/PASSWORD/CREDENTIAL 的已放行变量的值替换为 `[REDACTED]`。agy 记录的 provider 从 `google (agy subscription)` 改为 `google (agy)`。
- 离线测试 351 项通过（21 项真引擎跳过），没有调用真实模型或 agy。

## agy 失败恢复与会话记录随对局目录（2026-11-11）

- 起因：独立 clone 冷读跑 Carbon 自弈时，agy 1.5.5 把网络中断报成 `The stream was interrupted.`，不在 10-20 授权的精确 idle timeout 文本里，整盘锁住；放宽后重发 5 次，agy 会话里多出 6 条相同提示（中断后该会话每轮都报 ERROR，但结果里已有答复）。随后 box 重启清掉 `~/.local/state/llm-chat/`，两段会话映射丢失、无法续跑。
- 用户认为逐版本追报错原文不现实，问能否靠最大重试次数解决，并要求状态放项目目录下、不被 git 跟踪。核对原始依据：限制重发的书面理由是“失败不等于没执行”带来的重复提交、会话污染与实验条件一致性（design.md 第一节 10-15 段），不是怕服务商把重发误判为套取思维链而封号；后者在仓库里没有书面记载，相近的只有拒答立即终止、禁止主动探测拒答的规则，那也只写了用户决定与会话污染，没有写封号。
- 实施（design.md 第一节 2026-11-11 段）：先取回中断后已生成的答复（不重发）；llm-chat 结构化报错分类，传输类失败新盘默认每方每半回合最多自动重发 2 次并逐次审计；工具、拒答、空正文、包装层错误、外层超时等永不自动重发；`resume --retry-uncertain` 可显式授权传输类失败或进程被杀后的悬空调用。新盘会话记录放在 `runs/<tag>/.llm-chat/sessions/`（`.gitignore` 新增 `.llm-chat/`），旧盘续跑时复制迁入。
- 改动了仓内 llm-chat（`--sessions-dir`、`--accept-recovered`、`LLM_CHAT_ERROR`），不带新参数时行为不变；当时没有在跑的对弈实验。离线测试 347 项通过（21 项真引擎跳过），全部用假响应 / mock，没有调用真实模型或 agy。

## 公开前最后一轮上手检查与回归（2026-11-10）

- 从 `1319994` 的干净 `git archive` 副本验证，未使用本机未入库对局；核对近期提交、TODO、双语 README 与安装文档，未扩展已暂缓事项。
- 修正双语安装文档中的 DeepSeek 局面题示例：显式指定新 `--out`，避免默认写入已入库的 `quiz-batch2` 被防覆盖检查拒绝；说明后续 `judge/report` 使用同一输出目录。
- Python 3.13 新虚拟环境安装 `requirements.txt` 成功，Python **320 项通过、0 跳过**；阅读器安装锁定开发依赖并使用本机浏览器后 **90 项通过、0 跳过**（含浏览器与出片测试）。两批题库校验均通过，两棋种随机对局的暂停（退出码 3）、续跑与导出均通过；未发现偶发失败。
- 禁用 site-packages 验证评级快检、全部 9 批局面题报表及主 CLI / analyze / batch / quiz 帮助入口通过。入门文档本地链接有效，171 份正式棋谱齐全；当前受版本控制文件的基础扫描未发现个人绝对路径、私钥或常见密钥格式（不替代完整安全审计）。
- 本机默认 Python 3.15 安装 `pyffish` 时遇到 C++ 链接器无法识别 SDK 架构，改用 Python 3.13 完成回归；双语 README 与安装说明仅保留 Python 3.13 使用建议及工具链排查提示；本次验证记录集中在此，不据此断言其他平台不支持 3.15。
- 全程未调用真实模型；模型服务与订阅通道的线上可用性不在本次离线回归结论内。

## 开箱上手减步与信息架构优化（2026-11-09）

- **阅读器（`viewer/`）目录简写、自动伴随加载 `analysis.jsonl` 与空白页代表局入口**：
  - `viewer/app.js` 的 `fetchTexts` 支持 `?files=/runs/<目录>` 简写（自动补 `/game.pgn`），且当路径指向 `game.pgn` 时自动尝试请求同目录 `analysis.jsonl` 叠加恶手/失误徽章（404 静默忽略，测试 fixture 不发多余请求）；
  - 无参数打开 `http://127.0.0.1:8765/viewer/` 时，在 `#hint` 下方提供 4 盘代表性对局的一键直达链接（支持 `lang=en` 中英切换）；新增对应浏览器回归测试（JS 测试共 90 项全绿）。
- **`agi_chess/cli.py` 帮助信息与入口文档减步重排**：
  - `python3 -m agi_chess --help` 顶部补齐 `agi_chess.analyze`、`agi_chess.batch`、`agi_chess.quiz`、`analysis/rating/rate.py` 四个兄弟模块入口；
  - `README.md` / `README.zh-CN.md`、`docs/setup*.md`、`docs/viewer-guide*.md`、`docs/viewer.md`、`.agents/skills/replay-video/SKILL.md` 静态服务默认端口统一为 `8765`（免参 `node viewer/serve.mjs`）；
  - `README*.md` 重排为「零依赖 30 秒体验（看棋谱 / `rate.py report --boot 10` / `quiz report --batch batch2`）」与「安装规则依赖及 `random vs random` 0.1 秒试跑首盘对局」，并在「研究内容」下直接给出 4 条核心定量结论摘要；
  - `docs/setup*.md` 开篇表格新增「直达命令」列，补齐 `agi_chess.analyze`、`quiz report`、`engine:fsf:nodes=100` 示例及无引擎/无浏览器时的预期 skip 数说明；
  - 原进度文档（已归档至本文）将核心总结论、Opus vs Astra 34 盘总览表与 Opus Max 棋力定位定稿结论置顶；`docs/research*.md` 新增 `runs/` 目录前缀与实验批次映射表；`AGENTS.md` 补齐关键文档指针、5 个 CLI 入口与 `analysis.jsonl` 恶手字段口径说明。

## 公开前清理、依赖收敛与许可定案（2026-11-08）

- **彻底移除 cchess 依赖**：核实 `agi_chess/xiangqi.py` 自研 `pgn_move` 与原 `notation`（cchess）行为在标准局面完全一致、少见多兵局面更准确（遵照 xqbase 规范无歧义），已将 `notation` 改用仓内自研实现并彻底移除 `import cchess`。同步更新安装与依赖许可文档；全量 Python 测试在无 cchess 环境下验证通过。
- **清理硬编码个人绝对路径**：清理 `tests/test_claude_cli.py` 与 `docs/viewer-survey/` 中的硬编码本机绝对路径，全仓无个人用户名或路径残留。
- **分支清理**：核实 `x-viewer-en` 提交均已并入 `main`，已删除本地及远端分支。
- **新增 LICENSE 与 requirements.txt**：
  - 根目录新增标准 MIT [LICENSE](../LICENSE)（Copyright (c) 2026 xiaohuaxi），明确仓内自有源码、研究报告、题库与 `viewer/` 阅读器均采用 MIT 许可证；
  - 根目录新增 [requirements.txt](../requirements.txt)，固定规则库依赖版本（`chess==1.11.2`、`pyffish==0.0.90`）；
  - 更新 `README.md` 与 `docs/setup.md`：补充 `python3 -m pip install -r requirements.txt` 一键安装指引，并说明仅复算评级（`analysis/rating`）与浏览棋谱（`viewer/`）无需安装 Python 规则库；
  - 更新 `docs/license-review.md` 与 `docs/dependencies.md`：记录已定案方案，明确说明自有代码 MIT 与规则库 `chess`/`pyffish`（GPL-3.0-or-later）同进程运行的组合边界；
  - 更新 `AGENTS.md`：在硬约束中就地注明 `pyffish` 与 `python-chess` 属于对通用规范「禁强 copyleft」的刻意例外及理由（仅由用户 pip 安装、不随仓分发，冗余的 `cchess` 已移除）。
- **外部复现体验与测试细节修复**：
  - 补齐 `tests/test_cap.py`、`tests/test_runner.py`、`tests/test_quiz.py` 中起引擎用例的 `STOCKFISH_MISSING` / `FSF_MISSING` 跳过装饰器，无本机引擎时均优雅 skip；
  - 修复 `tests/test_move_meta.py` 未关闭文件句柄导致的 `ResourceWarning`，全套 316 项测试在 `-W default` 下零告警通过；
  - 修复 `analysis/rating/stats.py` 缺少未入库 `runs/` 目录时的未捕获 `FileNotFoundError`，改为输出友好提示引导使用 `python3 analysis/rating/rate.py report` 并干净退出；
  - `agi_chess/codex_cli.py` 支持通过 `AGI_CHESS_DEEPSEEK_CONFIG`（兼容 `AGICHESS_DEEPSEEK_CONFIG` 与 `LLMCHESS_DEEPSEEK_CONFIG`）或 `CODEX_HOME` 环境变量覆盖 DeepSeek 局面题配置文件路径；`.agents/skills/llm-chat/scripts/llm_chat.py` 的 `check_choice()` 优先报告无正文的 `tool_calls` / `annotations` 错误；`README.md` 与 `docs/setup.md` 补充 `python3 data/batch2/select_positions.py check` 离线题库校验说明；`.agents/skills/replay-video/SKILL.md` 改为仓库根目录相对路径说明。
- **内置 `.agents/skills/llm-chat/` 双通道调用层**：
  - 将 `llm-chat`（含 `scripts/llm_chat.py`、`scripts/agy_core.py` 与 `SKILL.md`）收归仓内 `.agents/skills/llm-chat/`，`agi_chess/chat.py` 默认直接调用仓内脚本（支持 `AGI_CHESS_LLM_CHAT` / `AGICHESS_LLM_CHAT` / `LLMCHESS_LLM_CHAT` 覆盖），移除对仓外用户级 `llm-chat` skill 的依赖；
  - 统一驱动两类通道：① 本地 Agent CLI 订阅通道（`claude`、`codex`、`agy`，未安装对应 CLI 时直接报未安装错误）；② HTTP API 通道（支持 `API_KEY_OPENROUTER` / `OPENROUTER_API_KEY` 与 `API_KEY_DEEPSEEK` / `DEEPSEEK_API_KEY`，仅配 OpenRouter Key 时 `deepseek:flash` / `deepseek:v4-pro` 自动走 OpenRouter 映射模型 `deepseek/deepseek-v4.1-flash` / `deepseek/deepseek-v4-pro`）。
- **`runs/` 正式对局与局面题产出物入库（约 17.6 MiB）**：
  - 仓库 `runs/` 现随仓包含全部 65 个正式模型对局目录——43 个模型互弈单盘目录 + 22 个模型对引擎目录（15 个单盘目录 `runs/<tag>/game.pgn` + 7 个多盘批次子目录 `runs/<batch>/<game>/game.pgn`，合计 171 盘）——的 `game.pgn`（包含原记录中各模型步的可见思考理由、耗时与 token 元数据）、`analysis.jsonl` / `analysis-summary.json`（170 盘）、`summary.json` / `summary.md`，以及 9 个正式局面题批次（`quiz-*`，共 50 份 `judged.jsonl`）的汇总判卷结果 `judged.jsonl` 与 `report.txt`；
  - 排除体积庞大的底层过程事件流 `game.jsonl`、重复的 `record.txt`、纯引擎互弈标定原始对局（结果已在 `analysis/rating/games-engines.csv`）及录屏 `.mp4` 视频；外部用户克隆后可直接用阅读器打开任意正式对局（如单盘目录 `runs/g7-c-opus-astra-1/game.pgn` 或多盘批次子目录 `runs/zc/maia-1900-s1-w/game.pgn`）。
- **根目录与 `docs/` 5 篇核心入门文档中英双语化**：
  - 按 `coclaw` 规范将根目录 `README.md` 设为英文主文件、新增中文版 `README.zh-CN.md`，首行互链；
  - 保留 `docs/{setup,viewer-guide,research,dependencies,license-review}.md` 中文原名确保仓内既有相对链接不断，新增对应英文版 `docs/*.en.md` 并完成首行中英互链与最新事实口径同步。
- **全仓更名为 `agi-chess`（Python 包 `agi_chess`）并更新双语 README 开篇**：
  - 按语法与生态惯例，Python 源码包目录与模块更名为 `agi_chess/`、环境变量改为 `AGI_CHESS_*`（兼容 `AGICHESS_*` 与旧 `LLMCHESS_*`）；其余项目名、文档标题、PGN `[Event "agi-chess <tag>"]`（含 171 份入库 `game.pgn` 及 `viewer/test/runs.test.js` 对本机未入库旧 PGN 的兼容）、前端包名 `agi-chess-viewer` 与临时目录前缀统一用连字符 `agi-chess`；
  - 更新 `README.md` 与 `README.zh-CN.md` 开篇导语，并在开篇醒目位置高亮展示零配置即用的交互式棋谱阅读器（`viewer/`）。
- **Linux (WSL2) 跨平台实测、干净克隆防覆盖加固与双语文档/Skill 对齐**：
  - 修复 `viewer/record.mjs` 在 Ubuntu 22.04 默认 FFmpeg 4.4 下因输出侧 `-frames:v` 提前关闭输出流导致 AAC 音轨末尾被截断约 3 秒的问题，改为在 `-vf` 滤镜链内用 `trim=end_frame` 精确截帧；
  - `viewer/record.mjs` 与 `viewer/shot.mjs` 改为在参数解析后按需动态加载 `playwright-core`（并为 `shot.mjs` 补齐 `-h/--help` 与参数格式校验），确保未执行 `npm ci` 的干净克隆环境下 `node viewer/record.mjs --help`、`node viewer/shot.mjs --help` 及 `viewer/test/` 下的纯 JS 测试正常跑通、浏览器测试按预期 skip；
  - `viewer/lib/bins.mjs` 在显式指定二进制名称或路径（含环境变量 `VIEWER_FFMPEG`、`VIEWER_FFPROBE`、`VIEWER_CHROMIUM`）不存在时直接报错，不静默回退到系统默认版本，并补 `.exe` 扩展名探测；`viewer/test/record.test.js` 与 `viewer/test/wrap.test.js` 仅在缺少依赖时 skip，避免吞掉真实异常；
  - 加固干净克隆下 CLI 防覆盖与友好提示：`batch summary` 与 `quiz judge` 在缺少底层原始 `.jsonl`（或单题原始记录少于已有 `judged.jsonl` 条目）时直接报错退出、拒绝覆盖已入库的 `summary.*` 或 `judged.jsonl`；`play --tag`、`batch run --batch` 与 `quiz run`/`copy` 拒绝复用已有已入库或已导出产物的目录；`export`、`resume`、`analyze`（不带 `--force` 时优先复用已有 `analysis-summary.json`）及 `rate.py export`（含缺少已完赛对局检查）在缺少未入库 `game.jsonl` 或标定目录时输出清晰中文提示；`data/batch1/select_positions.py` 补齐离线 `check` 子命令，`data/batch2/select_positions.py` 与 `quiz.py` 延迟导入规则库使 `--help` 与 `quiz report` 仅凭标准库即可运行；`stats.py` 用 `%g` 保留和棋 `.5` 分；
  - `.agents/skills/llm-chat/scripts/llm_chat.py` 的 HTTP 后端（DeepSeek / OpenRouter）将服务端工具调用计数检查移到空正文与 `finish_reason` 截断判断之前，`call_claude` 将 `check_no_tools(usage)` 及 `permission_denials` / `tool_calls` / `stop_reason` / `content` 工具块检查前置到错误分支之前，防止工具事件被当成空回复或普通失败自动重试；
  - 重新生成并同步全部 9 份 `runs/quiz-*/report.txt`（含新增 `quiz-6r`、`quiz-6r-sol` 的 `report.txt`），收紧 `.gitignore` 对 `runs/` 的白名单规则，统一 `docs/viewer-survey/record-experiment/package.json` 许可声明为 `MIT`，并对齐中英双语文档、`design.md`、CLI `--help` 及两份 `SKILL.md` 的细节说明；当时新增独立待办文件记录暂缓的非阻塞边角事项（现已合并至 [STATUS.md](../STATUS.md)）；
  - `tests/test_cap.py` 的 `--dry-run` 用例改用 `engine:stockfish:depth=1` 以免依赖本地未分发的 Maia 权重；`agi_chess/engine.py` 引擎搜索路径纳入 `~/.local/bin`；`viewer/shot.mjs` 将创建输出目录移至浏览器启动成功之后，`viewer/lib/bins.mjs` 在 Windows 下仅补全可直接无 shell 启动的 `.exe`；`viewer/test/{wrap,adjudication}.test.js` 自动优先选用仓内 `.venv/bin/python3`；`.gitignore` 补齐 `/.venv/`、`venv/`、`.env`、`.env.*`、`!.env.example`；
  - 在 Linux (WSL2, Ubuntu 22.04) 配齐 `.venv`、`viewer/node_modules`、`stockfish` 与 `fairy-stockfish` 后，Python 全套 320 项测试（含 21 项真引擎测试）与阅读器全套 89 项测试（含 Python 往返与 Chromium/FFmpeg 有声录制）均以 0 失败、0 跳过、0 `ResourceWarning` 全绿通过。

## 公开文档整理（2026-11-05）

- 三份内部发帖交接底稿已从版本管理内容移出，按维护者约定保存在被忽略的 `.local/archives/`，逐字及 SHA-256 核对一致；原本机仓外副本已在迁移验证后移除。实验结论沿用既有报告；独有的评级局限、费用复核和 Argon 1600 类比边界补回对应研究报告，研究索引同步导航。历史录屏经验保留技术比较与数字，注明私人本机材料的证据边界。
- 仅整理文档，未修改运行代码、规范、模型提示或原始记录，未调用棋手或引擎。文档差异和空白检查通过，README及docs共131个本地Markdown链接有效，授权三文件的本地归档再次校验通过；独立审查发现的历史模型选择遗漏已补齐并复核通过；本轮整理按用户确认单独提交，本地归档不入库。远端仍保持私有。

## 英文阅读器合回与验收（2026-11-05）

- 英文界面和显示名覆盖已合入 main；补齐算杀、领先达到门槛判胜、差距不足判和三类上限裁决的英文映射。新增实际裁决函数→两棋种 PGN 导出→阅读器的32组回归，仅 mock 引擎评分；README、setup 和阅读器指南已同步英文入口。
- 本机系统 Python 完整314项测试、阅读器85项全部通过且零跳过，包含象棋689盘69036步、国际象棋2101盘198676步旧记录回归。既有 Python 测试有未关闭文件的 ResourceWarning，未发生失败或 flaky；未安装依赖或重跑实验。
- `lang=en + names + openhold` 双棋种三类裁决短片6.40秒、192帧，1080×1440、H.264、30fps、AAC 48kHz 单声道；终局及总比分抽帧核验通过。默认中文16组画面逐字相同的既有证据沿用；独立代码、画面及录制说明审查通过。
- 旧英文 worktree 已在确认干净、功能等价和依赖归档校验后移除，分支保留。最终功能和验证以本节为准。

## 项目知识整理（2026-11-05）

- 已归档并移除仓内 `.agents/memory/`，项目知识统一沿用设计、跨轮思考及结果报告；本机记忆只保留文档导航与临时偏好。AGENTS 保留硬约束及累计汇报约定；运行代码不变，独立审查通过。

## 文档入口与许可研究（2026-11-05）

- 新增 [README](../README.md)、[研究索引](research.md)、[安装与运行](setup.md)、[阅读器指南](viewer-guide.md)、[依赖清单](dependencies.md)和[许可研究](license-review.md)。索引覆盖现有31篇结果报告，区分历史条件、样本单位与数据可用性；已补 Lichess 谜题 CC0 来源、日期与选题脚本。
- 评级默认1,000次自助抽样复算成功；两种仓内样例均实际播放到结束，播放测试12项通过。仅入库材料的临时副本也通过离线冒烟、样例重放及5项静态HTTP资源检查；这不代表全新平台安装或完整模型对弈已经验证。Python3.15缺规则库与系统Python3.9.6具有依赖的区别已写进安装说明。
- 许可研究区分公开源码、同进程规则库、独立UCI引擎、二进制分发与网络服务。`cchess 1.25.5` 元数据写LGPL而源码包LICENSE/文件头写GPL，不能当作已确认LGPL。最终许可、项目政策及发行范围待决定；未替换依赖。`llm-chat` 仍是外部依赖，当前获取缺口已说明。
- 此前文档与许可独立复核通过，96个本地链接有效、31篇结果报告齐全；尚未复核未来发行包、容器和所有引擎构建。

## Argon High 国际象棋估分复核（2026-10-31）

- 仅用既有实验复核，无新增评测。Lichess 1600 是合理但未验证的走子水平类比，不能当作下限；Blitz约1700／Rapid约1800仍是可能偏差数百分的主观中心。完整条件、证据断点与平台边界见[暂定定位报告](results/argon-high-chess-rating-20261019.md)的10-25、10-31补充。

## 对弈入口与离线验证（2026-10-31）

- agy／Gemini接入、拒答与工具停盘、显式空闲超时恢复及对应实验报告已完成。`runs/` 原始数据与视频继续留在本地，不入库。
- 提交前验证：Python314项通过；阅读器70项通过、2项跳过、零失败；独立只读核验与diff空白检查通过。既有测试有未关闭文件ResourceWarning，未发生测试失败或flaky。日志在工作区外 `/tmp/agi-chess-precommit-20261031-{python,viewer}.log`。

## 四局连播视频核验（2026-10-30）

- 既有 Argon–Opus 四盘已合成连播视频；仅展示副本调整姓名并隐藏思考 token，避免 Opus 上报0与恢复缺计造成误解。着法、结果、理由与原始棋谱保留，副本逐着核对通过。
- 成片672.50秒，3:4、1080×1440、H.264 High/yuv420p、30fps、AAC 48kHz 单声道，每步1.5秒、开局0.5秒、有走子音效；四局终局与总比分3:1抽帧核验通过。没有重跑模型或引擎。

## 国际象棋思考token对照（2026-10-25）

- 已重算原始每步用量并落盘 `results/thinking-tokens-argon-opus-20261025.md`。Argon对Opus完整三盘154步均值1405.9／中位786，第16手起1887.0／1266，量级更接近旧Opus xhigh（两组整盘均值1311.6–2180.5），低于旧Max同类对弈7195／2131.5。
- 旧Max对Max四盘：Opus／Astra均值7195／1101.9（6.53倍）、中位2131.5／217（9.82倍）；去前15手后均值比6.44、中位比5.29。旧CLI High三盘对弱Maia1100均值499.7／中位392，仅旧协议旁证；当前agy Opus High四盘220次回复thinking均报0，不能解释为无思考。
- 缺计分开：Argon第3局仅44/63步有完整用量；旧Max评级30盘2094/2096步完整（2步含旧拒答缺计）。不将缺失填0进分布。统计含同一步重选用量，逐步合计和原summary核验通过；无新模型或引擎调用、未读隐藏思考。token差支持保留略看好Max的工作假设，不能验证约100分差、更不能当算力或棋力倍数。

## Argon High 与 Opus Max 的主观估分（2026-10-25）

- 用户要求结合既有国际象棋实验给点估及相对强弱；本轮只重读记录，无新对弈或引擎重跑。暂估Argon High约lichess Blitz1700／Rapid1800，略看好Opus Max，差距按约100分理解；这是综合工作假设，不是实测评级、胜率换算或置信区间。先前Blitz1600–2000／Rapid1750–2100宽泛选对手范围保留，不能排除范围外实力。
- 依据：Argon对agy Opus High四盘3:1，但ACPL44.7／53.3、去开局及已分胜负后65.6／76.1，质量差距小于比分印象且开局重复；旧Opus5.5国际象棋30题各两遍，High→Max解中率65%→88%、平均损失372→122；Opus Max的30盘引擎评级新规回看锚约Blitz1795／Rapid1918。原始局面题240份作答型号核对为claude-opus-5-5。
- 限制：旧CLI stateless局面题的High不等于已核实相同预算的agy连续会话High，题目收益不能直接换算整盘Elo；Argon与Max尚无直接对阵，100分仅表示略偏向Max的主观判断。详细依据沿用 `results/batch1-depth.md`、`results/opus-max-rating.md`、`results/argon-vs-agy-opus-high-20261020.md`。

## Argon High 对 agy Opus 5.5 High 三局并发（2026-10-20，已完成）

- 用户要求并发再下三局国际象棋，沿用双方 agy Google 额度、high、独立连续会话、标准初始局面、real、理由plain、200半回合上限。型号已由当天 `agy models` 核实；Gemini／Claude组周额度61%／93%，五小时均100%。
- 已并发启动 `runs/argon-vs-agy-opus-high-20261020-1`（Argon白）、`-2`（Argon黑）、`-3`（Argon黑）；与10-19一局合计两家各执白两局。三个程序独立、共六个新会话，不共享棋手历史。
- 只被动监测，不主动探测拒答；工具／拒答仍停盘，其他调用结果不确定默认暂停。本轮用户新增的流空闲超时恢复授权与依据见下。
- 三局均已将死结束：第1局Argon白77回合胜（153半回合）、第2局Argon黑39回合胜（78半回合）、第3局Opus白64回合胜（127半回合）。本批Argon2:1，连10-19累计3:1，双方各执白两次。Argon本批0非法，Opus4非法均改正；无拒答或观察到的工具步骤。
- 完整报告 `results/argon-vs-agy-opus-high-20261020.md`：Stockfish19深度18全盘、18次22层关键搜索、规则重放通过。本批Argon／Opus ACPL50.3／55.4，胜率口径大失误9／10；累计ACPL44.7／53.3、大失误10／12。第1局Argon37.Rxh7+丢胜势，Opus49…Qd2丢优、52…Rd8送车；第3局Argon47…g6输掉可守兵残局。今日共享24／32半回合开局，不能将各局视为充分独立样本，不据3:1上调评级。
- 第3局89半回合后，黑方ply90报agy五分钟stream idle timeout。用户随后明确允许此类超时重试、不终止对弈，覆盖旧的无条件禁止恢复规则；工具／拒答规则不变。新增显式 `resume --retry-idle-timeout` 审计恢复，仅解锁精确匹配的一次idle失败，原始记录不删，其他失败与工具／拒答仍锁住；离线314项通过。
- 只读查明第3局后端在错误后已完成公开回复 `b4b3`（step134；step133为同超时错误），通过匹配旧公开reply字段路径识别，未读隐藏思考。已用该回复一次性回放补入ply90，并正常续跑，未重问该步、未改agy数据库／共享skill。依据与恢复适配器留run内；该回复token统计未知，记录明确标记，不能将缺计视为零消耗。
- 第3局下一次ply92仅98秒后再报同旧错误，后端无新错误step但已完成本轮回复。随后该run限定的适配器每轮只发一次请求，严格匹配本轮prompt、步骤完成和无新错误／工具后取回公开回复，直至终局；失败原文与证据保留。共19个回复用量缺计（90及92—126偶数），不据此比较token效率。
- 三局棋谱均已导出；三局连播视频在第1局目录 `three-games.mp4`，555.50秒、1080×1440、H.264／30fps、AAC，三局终局抽帧核验通过；localhost阅读器HTTP200可用。

## Argon High 国际象棋定位与对 Opus 5.5 High（2026-10-19，已完成）

- 历史比较已落盘 `results/argon-high-chess-rating-20261019.md`：核对旧 14 盘 Opus–Astra 与 30 盘评级原始记录，旧 Opus 均为 5.5，但主要评级锚是 max 新规回看约 Blitz 1800／Rapid 1920，不能当成 agy High 实测值。Argon 暂用 Blitz 1600–2000／Rapid 1750–2100 作为主观选对手范围，不是实测评级、置信区间或能排除范围外实力的界限。去前15手及已分胜负后 Argon 白／黑 ACPL 41.6／80.6，旧 Opus max 评级为50.3，不能从单盘全盘ACPL认定Argon更强。
- 用户明确指定新盘 Opus 走 agy Google 额度（覆盖此前 Claude 只走本机 Claude CLI 的默认约定）。已核对 `agy models` 有 `gemini-4-argon-high` 和 `claude-opus-5-5-high`，开局准备时两组周额度分别 70%／100%，五小时额度 51%／100%。已补仓库 `agy:<slug>` 入口，固定路由 llm-chat `agy/<slug>`，并扩展同后端失败即停、未完成调用锁续跑；无修改用户级 skill。离线311项通过、独立只读复核通过。
- 新盘 `runs/argon-vs-agy-opus-high-20261019` 已结束：Argon 执白 38.Qg7# 胜 Opus 5.5 High，共75半回合、约37分钟；双方 high、独立会话、标准开局、real、理由plain、上限200半回合。Argon39次调用1次非法越子后改正，Opus37次调用0非法；无拒答、空回复、调用失败、暂停或观察到的工具步骤。两方会话仅14/15/101步骤。工具尝试暂停、拒答立即终止、调用不确定即停，不自动重发。
- 完整复盘 `results/argon-vs-agy-opus-high-20261019.md`；Stockfish19深度18全盘＋12次22层关键搜索：Argon／Opus ACPL18.3／43.5，胜率口径大失误1／2、失误0／1、不精确2／3。Argon30.b3曾把优势送回均势；33…Bf6才是决定性错误，34…Nxf6是已劣势中的最佳抵抗，之后Argon正确得子并将死。去前15手和已分胜负后ACPL30.3／73.6。一盘胜局不据此上调或缩窄暂定等级分范围；历史比较报告已单列新局，不混历史分母。
- Opus的上游reasoning_tokens逐次报0，未核验底层thinking_budget，不能解释为无思考，也不能拿其数值与Gemini对齐；同名high不代表跨模型计算预算相同。棋谱已导出，视频117秒，已核验中盘／终局画面。

## Argon High 两种棋复盘（2026-10-19，已完成）

- 中国象棋复盘已完成：`results/argon-high-xiangqi-20261019.md`。确证 7.车九平八挂车、7…马８进７漏吃，分别亏 430／476 厘兵；第 6、11 回合进底线是正常兑车。Fairy-Stockfish 深度 16 全盘分析：大失误红 5/75、黑 3/73（分母为未分胜负步），合计 8/148；ACPL 红 58.7、黑 48.2。关键主变及可见理由证据留 run 内，单盘不给人类段位。
- 国际象棋 `runs/argon-high-chess-self-20261019` 已结束：双方 `gemini-4-argon-high`、high、独立连续会话、标准开局、real、理由 plain、200 半回合上限。白方 43.Rxh5#，85 半回合，约 64 分钟；白 44 调用、黑 43 调用，各一次非法（己方占格／越子），均改正。无拒答、空回复、调用失败或暂停；两方 agy 会话仅见用户／模型／上下文步骤。开局前型号已核实，周额度剩 77%、五小时额度剩 80%。
- 国际象棋复盘：`results/argon-high-chess-20261019.md`。Stockfish 19 深度 18 全盘＋22 层关键局面复核；胜率口径双方大失误 0，白／黑失误 0／2、不精确 4／7，ACPL 21.4／42.2。前 17 回合质量好，之后黑方高估后翼攻势、连续防守失误，白方取得优势并完成将杀；解释有可证伪错误，不能等同真实落定着法。仅一盘，不换算 Elo，不依据自弈给模型排强弱。
- 两种棋的逐步分析和主变证据均留 run 内，不向棋手发送复盘。国际象棋棋谱已导出，备用视频 `replay.mp4` 132 秒，画面及编码核验通过。

## Argon High 自弈（2026-10-19，已完成）

- 用户要求再安排一盘双方 Argon High 的中国象棋。已核对 `agy models`：`gemini-4-argon-high` 可用；开局前 Gemini 周额度剩 83%、五小时额度剩 86%。
- 从正式入口完成 `runs/argon-high-self-20261019`：双方同型号、High effort、独立连续会话、标准初始局面、real 协议、理由 plain、200 半回合上限。黑方第 79 回合将死，共 158 半回合，耗时约 3 小时 2 分钟；双方各 79 次调用，全部首答合法，无空回复、拒答、调用失败或暂停。仅一盘，供观察下法，不据此定级。
- 运行期间及结束后被动核验两方 agy 会话步骤：均只有用户、模型、上下文和一次系统自动摘要，未发现工具步骤。红方会话 `97009028-05bc-41d0-9ae8-4d63068d5168`，黑方 `fe473aaf-cdc0-4e08-ab83-99e77e861315`。沿用调用不确定即停、工具尝试暂停、拒答立即终止规则，没有主动探测拒答。
- 已用当前代码导出 `game.pgn` 和 `record.txt`；备用视频 `replay.mp4` 已完成，241.50 秒、1080×1440、H.264 / 30fps、AAC。中盘和终局抽帧核验通过，本机阅读器 HTTP 200 可用。

## Gemini 调用结果不确定时阻止重复提交（2026-10-15）

- 已更正此前续跑 503 判断：升级后的 CLI 失败带的是旧错误，后端已追加同一步请求并生成回复；红方还出现两次非附件文件工具尝试。旧盘前 8 步保留为历史样本，红方后续会话已污染，不再续接。不能据旧错误断言 Ultra 后仍无容量。
- 项目端已加 Gemini 失败即停：非零、超时、包装/解析异常、空回复及无效 META 都不自动重试，限额等待也不绕过；记录完整调用错误及 `outcome=uncertain`，不判棋手输。发送前写 `call_started`，未完成调用及旧 Gemini `call_fail` 都锁住手工 resume 和 runner 入口；拒答立即终止保护保留。
- 这是项目防重复提交修复，agy 的旧错误误报和上游工具隔离问题仍是外部限制；未修改用户级 skill、agy 配置或真实会话数据库。其他后端的同类理论风险未扩大修复，边界和已核实/待验证前提见 `docs/design.md`。
- 用户新增工具规则已接入：所有后端明确的工具调用/尝试（含执行失败、权限拦截、非附件读取）在重试前暂停，独立记工具证据并锁住续跑，不混成拒答。旧 GPT 工具检查保留。上游未上报的内部工具仍是观测盲区，不能把“没报工具”当作零工具证明。
- 离线验证：全量 Python 303 项通过；随后补齐局面题批次停止与提示语边界，受影响的 chat / runner / quiz / batch 117 项全部通过。检测均用 fake/mock；本次修复未调用真实模型。独立只读复核通过。

## 拒答立即终止（2026-10-15）

- 用户新定：所有服务商出现防思维链泄露类拒答就立即终止并回报，不重问、不改措辞、不自动续跑；棋手写可见理由不是索取加密思考。覆盖 10-02 被拦继续与「简短」兜底的旧约定。仅被动监测正常对弈，禁止向真实模型主动诱发或探测拒答，检测验证只用本地假响应 / mock。
- 已接入统一检测和终止记录：llm-chat 报错在调用重试前识别，成功正文、Claude transcript、direct / legacy 同样适用。保存服务商、半回合、完整原始证据；不记棋手输赢，拒答盘的 resume 被锁住。空回复和 503 无明确拦截证据时不算拒答；Gemini 按上述调用结果不确定规则立即暂停，其他后端沿用普通失败处理。
- 验证：`/usr/bin/python3 -m unittest discover -s tests -t .` 294 项全部通过；拒答用例全部使用本地假响应 / mock，没有向真实模型发送探测提示。

## Gemini 3.8 Flash 自弈（2026-10-15）

- 用户要看一盘 Gemini 3.8 Flash 之间的中国象棋对弈，优先用棋谱阅读器观看。
- 已接入 `gemini:<agy models 的完整 slug>`，整盘仍走用户级 llm-chat，Google 订阅。`gemini-3.8-flash-high` 已实际接通；棋手仅配置文件查看、关闭规则继承、不提供附件，没有命令执行或引擎工具。共享调用层事后检查非附件读取及非许可工具，但并非所有读取尝试都能在执行前拦住，旧局已经暴露此限制（见下）。
- 旧局停止：`runs/gemini38-flash-high-self-20261015`，游戏记录只有 8 个半回合、无非法着法或拒答。最初免费模式遇到真实 503 后暂停；用户订阅 Ultra 后明确要求恢复，周额度剩 98%、5 小时额度剩 94%。后经会话数据库核验，升级后实际已生成着法，agy 却返回了升级前的历史 503，导致同一步被反复提交，红方会话已不适合继续实验。旧记录保留，不再续跑。
- 新局已完成：`runs/gemini38-flash-high-clean-20261015`，双方 `gemini-3.8-flash-high`、High effort、独立连续会话、标准初始局面、real 协议、理由 plain、200 个半回合上限。黑方第 52 回合将死（104 个半回合）；红方 55 次调用、3 次重选，黑方 53 次调用、1 次重选，全部调用成功，无拒答、空回复或服务端报错。两方本地会话记录核验均未发现工具步骤，各有一次系统上下文摘要。只有这一盘完整对局，供熟手直观看下法，不据此定级。
- 新局一次性驱动使用现有 `chat.call(waits=())`，调用失败立即暂停、不自动重试；没有修改用户级 skill。运行期间的程序修复未热加载进棋手进程，之后正式入口已具备持久化防重复提交和工具暂停保护。
- 已用当前代码导出 `game.pgn`，阅读器可逐步看理由；备用视频在同目录 `replay.mp4`，160.50 秒、1080×1440、H.264 / 30fps、AAC，已抽查中盘和终局画面。浏览器控制通道不可用时，可自行打开本机阅读器链接，或打开视频；阅读器仍按项目 skill 经 localhost 静态服务使用。
- 本机默认 `python3` 已变为缺棋规依赖的 Homebrew 3.15；对局及验证用 `/usr/bin/python3`（3.9，原有 chess / pyffish 均可用）。接入验证：Python 284 项通过；viewer 70 项通过、2 项跳过。
- 续跑排查结论：实际走 `llm-chat → agy`，没有调 `claude -p`，双方串行。最初按 503 推测容量不足，后被更具体的数据库证据修正：红方 agy 会话 `aebd1228-d134-4815-ada1-95b3203db648` 只有 11:31:55 / 11:44:51 两条真实 503；15:07:48 的 step27 已答 `h6g6`，15:11:03 的 step36 已答 `h6h4`，CLI 却仍将历史 step23 的错误作为当轮失败返回。15:08 的重复调用还产生两次非附件文件工具尝试：`/proc/self/cmdline` 进入工具后因文件不存在失败，`/etc/hosts` 被拒绝；不能再声称本盘所有调用始终零工具。未发现引擎访问。黑方未被此次重复调用污染。用户最近交互会话 `f94b318a-312f-4fc2-bfe1-83a0c7e68a9d` 同模型正常响应，是纠正判断的重要对照。具体 CLI 内部根因未核实，不能把这几次升级后报错当作真实限流或容量不足。

更新：2026-10-04（用户拍板三件：中国象棋暂不补人类段位；评测统计脚本和人类刻度数据入库 `analysis/rating/`；以后对引擎的对局到半回合上限按引擎评分判，已实现，按新规则回看国际象棋落在原范围低的那头，约超快棋 1800、快棋 1920。此前 2026-10-03：opus max 对引擎的棋力定位已完成：国际象棋 30 盘、中国象棋 37 盘全部下完，结论定稿，见文件顶部「opus max 棋力定位」。此前 2026-10-02：棋谱阅读器加走子音效，已合回 main。此前 2026-10-01 凌晨：巅峰对决 opus max 对 astra max 两种棋各 4 盘下完：国际象棋 opus 3 比 1、中国象棋 4 比 0，都没打平、不加赛。此前 9-30 晚：用户定模型对模型对弈双方思考延续方式一致、Claude 对 GPT 双方都带思考，drop_thinking 默认关维持。此前同日：opus 去掉此前思考对 astra xhigh 两种棋各 4 盘；整盘接入「去掉此前思考」开关，理由措辞按棋手分简短 / 详细；opus xhigh 对 astra：国际象棋 xhigh 补到 6 盘、max 补到 4 盘；中国象棋 astra max 4 盘；棋谱阅读器第 1–5 步做完、版式定稿，已合回 main）。

## 第一批结论（opus，只能看方向）

- **思考深度影响大**（`results/batch1-depth.md`）：局面题 480 次作答，medium/high→max 两种棋没有一个局面变差（中国象棋谁能吃到谁类 11 好 0 坏，国际象棋 15 好 0 坏）；medium 和 high 分不开。max 花费约为 xhigh 的 4–5 倍。
- **思考延续是次要因素**（`results/batch1-carryover.md`）：思考能带过去、模型也用得上（37/37、6/6 对 0/6）；但 high 档 15 盘里，中国象棋三档大失误率看不出差别，国际象棋只有个位数件数的迹象。用户原假设「每步丢思考是根源」不被支持。

## 第二批结论（opus xhigh，stateless，只能看方向）

- **块 0**（`results/batch2-0.md`）：加中文提示后英文作答从 40%/32% 降到 3.3%。
- **块 A**（`results/batch2-capture.md`）：多数昏招是看见了但判断错；先列威胁时中国象棋 221 条列对 220 条。自查、先列威胁只压下直接白送子，大失误总数、看杀、国际象棋都没改善；附合法着法无用。
- **块 B1+C 国际象棋棋力**（`results/batch2-chess-strength.md`）：约与 Maia-1900 相当（10 盘名义 70%，按局面约 55%）；session 对 stateless 8 对，延续仍是次要。
- **块 B2 中国象棋棋力**（`results/batch2-xiangqi-strength.md`）：对 Fairy-Stockfish nodes=30/100 各 8 盘，合计 41%，落在 nodes 10–100 这一段；大失误 29 条里 14 条是谁能吃到谁（多为漏看相 / 象）；8 盘被将死里 4 盘是在没输的局面一步走进杀。

## 第三批结论（opus，只能看方向）

- **块 A 说明理由**（`results/batch3-reason.md`）：局面题中国象棋 87 次、国际象棋 42 次，写理由不改变下法和昏招率；约一半昏招能从理由里的一句错话定位错因，没想到的候选和应着照样看不出。
- **块 B max 整盘**（`results/batch3-maxdepth.md`）：计划 16 盘，因太耗额度只下完 6 盘。max 6/6 全胜，同开局 xhigh 3.5/6，每步平均亏损更低；但国际象棋大失误率没降（7.3% 对 6.9%），对手每盘都送过分。每次调用花费是 xhigh 的 3–8.5 倍，钱几乎全花在思考上，缓存省不了多少。

## 第四批结论（opus high，stateless，局面题，只能看方向）

- **棋盘给法**（`results/batch4-presentation.md`）：给得越全不一定越好。中国象棋只给子力清单最好：29 个局面每题 6 遍、各 174 次作答，对三样全给大失误 21% 对 34%、「谁能吃到谁」10% 对 25%，区间不含 0，但变坏局面 4 个和 2 个、没过门槛，判「分不开，按简洁选」。只给棋盘第一轮看着好、复核回落，还会把黑方「車」认成自己的车。国际象棋只给字母棋盘和 FEN + 字母棋盘分不开（21 个局面，各 126 次作答）。只测了 high，不能直接外推到 xhigh。
- **默认给法已改**（提交 255e6fd）：中国象棋只给子力清单；国际象棋 FEN + 字母棋盘不变。旧给法用 `show=all` 逐字复现，改默认之前开的中国象棋批次续跑要带 `--set show=all`。
- **棋力放到人群里**（`results/rating-reference.md`，文献调研）：~~国际象棋约等于 lichess 超快棋活跃玩家前 12–15%，折 FIDE 约 1740–1840~~（2026-10-03 作废：「Maia-1900 ≈ lichess 1900」的锚错了，xhigh 重读约超快棋 1600–1750、前 27–40%；opus max 见上「opus max 棋力定位」）；中国象棋查不到人群分布也没有人机刻度，只保留相对强弱。

## 第五批结论（opus / sol / DeepSeek，局面题，只能看方向）

- **sol、DeepSeek 都证明了工具隔离**（`results/batch5-isolation.md`）：抓请求和真调诱导都确认发给模型的工具数是 0，事件流和会话记录里也没有工具调用，已接入当棋手；目前只支持 stateless 的局面题，整盘对局入口还没接。
- **三家在现在的默认给法下都没有明显吃亏**（`results/batch5-cross-model-presentation.md`，已补测）：默认给法不改——中国象棋只给子力清单，国际象棋 FEN + 字母棋盘。sol 中国象棋补到每题 6 遍后，偏「全给」的倾向没站住：大失误 4 好 8 坏、区间含 0；只给清单时「谁能吃到谁」更多（3 好 9 坏，区间不含 0），看杀反而更好，两头抵消。DeepSeek 补了缺的三档和第 2 遍（余额再次用完，每题 1–2 遍，国际象棋 board、fen 不足 1 遍、只作参考）：中国象棋三档分不开；国际象棋只给棋盘最差（大失误 71%，读错 2–3 次），支持保留 FEN + 棋盘。看杀已按 opus 口径重算。只能看方向。

## 基础设施收敛：模型就是真实棋手（2026-09-28）

- **整盘协议**（`design.md` 第九节，`--protocol real` 为默认）：每方一段连续会话；只给轮到谁、对方上一步、当前局面；**不再报将军**，子力清单不写子数，国际象棋对方着法只写 UCI；着法记录只在会话第一条给一次；不要求中文；只需给出着法（英文、只回一行着法也读得出；9/29 起默认着法前写理由，见「已拍板」）；非法只说「不合法」（纯写法问题照实说），一手棋最多 3 次（9/29 起，原 4 次），用完判负，赛制写进系统提示。拿不准的几条和 astra 一起定。旧提示和调用保留为 `--protocol legacy`，旧数据逐字复现；局面题默认仍是旧的。
- **棋手走 llm-chat**（`agi_chess/chat.py`）：`claude:opus`、`codex:sol`（gpt-6-sol）、`deepseek:deepseek-v4-pro` 三路都支持连续会话。隔离与跨轮思考实测（`results/llm-chat-isolation.md`）：Claude、DeepSeek 零工具；**GPT 请求里仍挂着 4 个 code mode 工具，执行层关着、调出来也落空**，程序每轮查它的会话记录，出现工具调用就暂停；Claude、GPT 思考能带到下一轮，DeepSeek 不带。llm-chat 下 GPT 不再带 `~/.codex/AGENTS.md`。
- **新协议下给法复测**（`results/batch6-real-presentation.md`，opus high 387 次、sol high 174 次，只能看方向）：默认给法不改。中国象棋 opus 仍是只给清单最好，sol 三档分不开；国际象棋 opus all 对 board 分不开。不报将军后没看到变差，首答非法全是走法没套对，和被将军无关。
- **opus 对 sol 首局**（`results/game-opus-vs-sol-1.md`，xhigh，每种棋 1 盘，只能看个样子）：两盘都是 opus 执先将死 sol，双方 0 非法、0 工具调用、0 异常；互相送子漏吃明显。opus 每步思考中位 143（国际象棋）/ 2,386（中国象棋）token。
- **opus 对 astra 国际象棋**（`results/game-opus-vs-astra-1.md`，双方 xhigh，6 盘互换先后，标准开局，着法前写理由，只看方向）：astra 4 比 2（前 4 盘 2 比 2、执白全胜，补的 2 盘 astra 都赢）；0 判负、0 续跑、0 工具调用、0 故障，非法 7 次（opus 5、astra 2）都一次改对。略偏 astra 但分不开：每步平均亏损合计 opus 61.0 / astra 55.0，lichess 大失误 23 / 19。思考中位 opus 682、astra 173 token，耗时中位 13.5 / 16.1 秒；opus 六盘 $26.51。两边都有「对方白送的子连着几步没吃」这类没看到的错，也有理由里算了应法却算错的；补的两盘 opus 一盘车走到挡住自己象的格子被两步杀，一盘马挡住自己后的保护被一步杀，都没看到。
- **opus 对 astra 中国象棋**（`results/game-opus-vs-astra-xq-1.md`，双方 xhigh，4 盘互换先后，只看方向）：opus 4 比 0 都将死；0 判负、0 续跑、0 工具调用，非法只有 astra 1 次、一次改对。大失误 opus 15 / astra 21（件数 7 / 12），每步平均亏损合计 134.5 / 177.7，差距没比分悬殊，第二轮两盘双方都乱。两家共同盲点：车走到自己炮后面被对方炮隔炮打，4 盘出现 3 次，对方每次都没吃，最长连着 9 步。思考中位 opus 2,171、astra 409 token；opus 四盘花费 $12.68。
- **opus xhigh 对 astra max 国际象棋**（`results/game-opus-vs-astra-max-1.md`，4 盘互换先后，只看方向）：2 比 2；非法 5 次全是 opus、都第二次改对，0 故障。astra max 每步思考中位 416（xhigh 173）、每步多等约 7 秒；每步平均亏损 opus 35.7 / astra 37.1、lichess 大失误 6 / 6，都比 xhigh 六盘低，但同盘 opus（一直 xhigh）降得一样多，归不到 max 头上。opus 四盘 $12.49。
- **opus xhigh 对 astra max 中国象棋**（`results/game-opus-vs-astra-max-xq-1.md`，4 盘互换先后，只看方向）：2 比 2（xhigh 时 opus 4 比 0），都将死；非法只有 opus 2 次（一次第一步回复只有一行 `<reasoning_effort>40</reasoning_effort>`、没写着法，一次塞象眼），0 故障。astra 每步平均亏损 177.7→71.9、大失误率 23%→7.8%，但同盘 opus 也 134.5→66.7；astra 相对 opus 的亏损差距从多三成缩到多一成，方向上支持 max 对 astra 的中国象棋有用。astra 思考中位 409→1,237 token、耗时 22→49 秒；opus 四盘 $24.62。输棋仍多是一步漏看：opus 车吃象漏了另一只象能吃回，astra 两次在均势下走进一步杀。
- **整盘会话里思考量偏低的诊断**（`results/thinking-in-session.md`，国际象棋 12 个局面，只能看方向）：不是 bug，effort 已传到。主因是会话连续本身少想（同局面约为新会话的四分之一），加上那盘从标准开局背谱、后段一边倒残局；新提示只少一到两成。之前「低一到两个数量级」是拿错了基准（5,700–10,000 是中国象棋 stateless；国际象棋 xhigh 整盘 stateless 1,265–1,432、session 710–809）。没看出想得少带来稳定的质量下降，整盘默认仍用 xhigh。
- **能吃未吃 / 白送未被吃**（`results/missed-captures.md`，截断实战会话重问，14 例、专挑失败点，只能看方向）：14 例里 13 例是没看到（1 例算过、判断错）；同一处问「列出所有合法吃子」26 次全列对，是注意力问题、不是读盘或规则。按纵线列子、加棋盘、上一步写子名、国际象棋加清单、系统提示讲全规则都没明显改善。**唯一明显起作用的是 opus 续接时不带此前思考**（可见理由照带）：84 遍里吃到 16 → 44，国际象棋兵吃后那例 0/18 → 16/18，普通局面没看出变差、输入约少五分之四；但 7 个例子里只改善 3 个，开局那种怎么都不吃。astra 新会话国际象棋有点方向（17/28 对 7/28），中国象棋炮隔炮打车几乎怎么改都看不到。
- 冒烟：opus 对 fsf、sol 对 opus 各一盘（medium，6 个半回合），会话续接、用量、工具调用兜底都正常；非法计数、重选、判负、续跑用离线测试桩验证。
- **去掉此前思考接入整盘**（2026-09-30，`design.md` 第九节「去掉此前思考」）：按棋手分设 `drop_thinking`（只有 Claude 棋手能开，默认关）；理由措辞 `reason` 同日定为默认 `plain`（不修饰，见「已拍板」），`brief`（简短）可选，`detailed`（详细）弃用：opus 去掉思考 + 详细频繁被安全防护拦下，用户定不改措辞绕。冒烟（国际象棋 6 个半回合，medium，当时还是详细版）：两次续接 `thinking_dropped` 都是 1、无告警。
- **opus 去掉此前思考 对 astra**（`results/game-opus-drop-vs-astra-1.md`，双方 xhigh，两种棋各 4 盘互换先后，理由「简短」、与之后「不修饰」合并统计，只看方向）：国际象棋 opus 3 比 1（基线带思考 6 盘 2 比 4），中国象棋 4 比 0（基线也是 4 比 0）；0 判负、0 续跑、0 工具调用。opus 每步平均亏损国际象棋 61.0→42.4、中国象棋 134.5→54.6，漏吃步数 4→2、14→2，但同盘 astra 也一起降（中国象棋 177.7→75.9），两家相对差距中国象棋几乎没动，归不全到去掉思考上。代价：opus 每步思考国际象棋约翻倍、中国象棋约三倍（中位 2,171→6,135），中国象棋每盘 $3.17→$9.08、每步多等约 45 秒。opus 389 次调用被拦 2 次（`[reasoning_extraction]`，含国际象棋第 132 个半回合那次），都一次重答就过。
- **巅峰对决 opus max 对 astra max**（`results/game-opus-max-vs-astra-max-1.md`，两种棋各 4 盘互换先后，双方带思考、理由「不修饰」，只看方向）：国际象棋 opus 3 比 1、中国象棋 4 比 0，都没打平、没加赛；8 盘都将死，0 判负、0 续跑、0 被拦（317 次 opus 调用）、0 工具调用，非法只有 opus 1 次。同是 astra max，opus 从 xhigh 换 max 后两种棋从 2 比 2 变成 7 比 1，astra 相对 opus 的亏损比例国际象棋 1.04→1.23、中国象棋 1.08→1.57，中国象棋厘兵大失误 3 对 12。中国象棋开局挂炮（卒７进１后车二进七吃炮）opus xhigh 此前 4 盘都没吃，max 两盘都吃了。代价：opus 每步思考中位国际象棋 2,132、中国象棋 7,224 token（xhigh 448 / 2,823），8 盘 $91.35、单盘最高 $25.08（上限 $60 没碰），中国象棋最长一盘 3 小时 44 分。国际象棋 opus 执白两盘前 43 个半回合相同，中国象棋两盘 astra 开局就送炮，样本小。中国象棋最长那盘（x-astra-opus-2）astra 的会话在第 109 个半回合被 codex 自动压缩过一次，之后 18 步在压缩后的上下文里走（10-06 补记，见结论文档「逐盘」表下）；其余各盘两方都没压缩。

## 已完成

- 设计与前提核实 `design.md`、跨轮思考调研 `thinking-carryover.md`；引擎 Stockfish 19、lc0、Maia 1100–1900（`~/.local/share/maia/`）。
- 程序 `agi_chess/`：对弈循环、两个棋种模块、事后分析器、局面题（含各提示档与「说明理由」档）、随机开局、批量跑盘、限额等待续跑；着法提取的改口修复已合（a363108）。离线测试 320 个全过。
- 第一至四批全部实验和结论文档，第一轮总结论 `results/summary-round1.md`，棋力人群对照 `results/rating-reference.md`。`runs/` 已随仓入库 74 个正式对局/局面题目录的 `game.pgn`、`analysis*.json*`、`summary.*`、`judged.jsonl`、`report.txt`；原始大文件 `game.jsonl`、`record.txt`、`.mp4` 及新跑目录由 `.gitignore` 忽略。
- 棋谱每步带元信息（2026-09-28）：`game.pgn` / `record.txt` 每步评注里写 `[%emt 用时]`（PGN 标准命令）和自定义的 `[%think] [%out] [%in] [%cacheread] [%cachewrite]`、非法 / 被拦 / 空回复次数，后端没给的项省掉不补 0（`design.md` 第四节）。含 `game.jsonl` 的本地已结束对局可不用重下直接重导：`python3 -m agi_chess export runs/<tag>`（已入库 `runs/<tag>/` 自带最新 `game.pgn`、不含 `game.jsonl`，无需运行 `export`）。
- 局面给法开关 `show`（all / board / pieces / fen / boardpieces），整盘和局面题共用，默认按第四批结论。
- 棋谱阅读器（`docs/viewer.md`，2026-09-30）：方案第 1–5 步（导出、解析、打样、页面含窄版 / 宽版 / 播放 / 录制接口、录制脚本 `viewer/record.mjs`）已实施完，版式用户已定稿，2026-09-30 合回 main（阅读器认得 `drop_thinking` 对局的 `[%dropped]` 评注）。一条命令出 3:4 mp4，用法见项目 skill `.agents/skills/replay-video/`。第 6 步走子滑动动画（两种棋，默认 0.3 秒、算在每步间隔内）2026-09-30 做完并合回 main。合回时已用新代码把当时已结束的对局重导（`python3 -m agi_chess export runs/<tag>`）；合回时还在下的对局（进程里跑的仍是旧代码，如 g6-x-opusdrop-astra-2）结束后要再重导一次。
- 阅读器走子音效（2026-10-02 合回 main）：落子 / 吃子各一声、将军不单配、终局再一声，两种棋共用 CC0 素材（`viewer/vendor/sounds/`）。录视频默认有声（单声道，落子峰值约 -10 dBFS、不做整体归一化），`--vol` 调、`--no-sound` 关；网页默认静音，`sound=1` 开。默认音量按「多数人手机音量约一半」的实测研究定，不再压低（调研见 `docs/viewer.md` 音效一节）。同次修了评注在「……」「——」后断行、读回多一个空格的问题，受影响的已结束对局已重导。
- 连播开局停留控制（2026-10-04）：阅读器新增 `openhold`，每盘初始局面停留时间可独立设置，默认仍同 `gap`；视频核验使用0.5秒。该功能及英文界面已合入main，见11-05验收。
- 开源跨平台兼容性与文档收敛（2026-11-08）：补齐 `viewer/` 跨平台 `ffmpeg` / `ffprobe` / Chromium 查找与 `serve.mjs` CLI 入口、`viewer/lib/replay.js` 对 `analysis.jsonl` 的走子坐标与走前局面校验及分棋种恶手口径（国际象棋 `lichess`、中国象棋 `cls`）、`record.mjs` 输出防覆盖（`--force`）、`agi_chess/engine.py` 跨平台引擎探测（含 `/usr/games` 及环境变量）、`viewer/app.css` Linux CJK 楷体与中文字体回退栈；修正 `.agents/skills/replay-video`、`.agents/skills/llm-chat`、`AGENTS.md` 与双语文档对已入库 `runs/` 的说明。

## 已拍板

- 国际象棋三次重复、五十回合由程序自动判和；中国象棋对手用本机 Fairy-Stockfish 限节点数或深度，不引入 Pikafish。
- 整盘对局默认 effort 用 xhigh。「请用中文回答」不要了（2026-09-28 用户定：语言不影响棋力）；「说明理由」9/28 也定了不要，9/29 改为整盘默认要（见下）。
- 整盘协议「模型就是真实棋手」是原则，不再当变量测；棋盘给法是基础设施里唯一可能还有变数的地方。
- **不另做「列候选着法」的一档**。
- **max 整盘实验因额度原因提前停了**（16 盘只下完 6 盘，其余作废）。要重开得先定额度上限，一次只开 2–4 盘。
- 大失误门槛两种棋暂不统一，各在棋种内部比较；要跨棋种比时按同一门槛重算。
- 整盘（2026-09-29 用户定，`design.md` 第九节）：
  - 每盘每方一个会话连续下不变。会话里比新会话想得少，但缓存命中、更省，接受。
  - 整盘从标准初始局面开始，不用预设均势开局或随机开局，背谱也无所谓（原「等用户拍板」里预设开局那条就此定了）。
  - 棋手除了着法还要写出这步的理由，导出棋谱时进该步评注；`--reason off` 可关。这条推翻 9/28「说明理由不要了」。「详细」措辞放弃（2026-09-30 定：opus 去掉此前思考 + 详细时频繁被安全防护拦下，不改措辞去绕，`detailed` 档只为复现保留）。
  - 理由措辞默认「不修饰」（2026-09-30 用户定，`reason=plain`）：「先用你自己的话写出这步的理由（为什么这样走）」，去掉「简短」二字，写多少由模型自己判断。之前的默认「简短」（`reason=brief`）保留可选；两者差别很小（`results/missed-captures.md` 3.5：不修饰 84 次零拦截，漏吃上和简短持平），**不当作变量，之前用「简短」下的对局仍然有效、数据合并统计**。已开局的记录续跑照开局时存下的系统提示，不受影响。
  - 非法上限：同一手棋连续 3 次非法直接判负（原 4 次），不设整盘总数上限。这是本项目自定的赛制，不是正式棋规；写进系统提示预先告知。legacy 仍 4 次；改之前开的 real 盘续跑按开局时记下的 4 次。
- 「程序把吃子关系告诉棋手」那档不跑；x2-25 从题库剔除。
- 国际象棋棋力不再对 Stockfish 限分测上限。（2026-10-01 opus max 棋力定位按方案重新用了 Stockfish 限强档，只当刻度上的一档、分数从引擎标定来，不读名义分。）
- **防思维链泄露类拒答立即终止**（2026-10-15 用户定）：覆盖所有服务商、real / legacy / 旧记录；保存原始证据并回报用户，不重问、不改措辞重试、不自动续跑，不判棋手负。10-02 的「被拦不停盘」及简短措辞兜底已作废；此前重问续下的实验结果保留为历史事实。
- **中国象棋暂不补人类段位**（2026-10-02 用户定等国际象棋结论出来再议；10-04 国际象棋结论出来后再定：暂不补）：结论只给 Fairy-Stockfish 阶梯上的相对位置，不装皮卡鱼论坛引擎天梯那套。理由：能找到的可用锚（天梯基准）在职业水平，离 opus 太远，一路换算下来不可靠。补法留在 `results/opus-max-rating.md`「为什么不给人类段位」一节。
- **评测的统计脚本和人类刻度数据入库**（2026-10-04 用户定，已做）：放在 `analysis/rating/`。`rate.py report` 离线复算 `results/opus-max-rating.md` 的全部刻度数字（不要 `runs/`）；同目录有引擎标定和 opus 对局的战绩（`rate.py export` 从本机 `runs/` 导出）、第三方人类刻度数据 `human-scale.json`（lichess 机器人分、lichess 分布、ChessGoals 表，2026-10-01 抓取，带出处）；`stats.py` 读本机 `runs/` 出花费、思考等对局明细。节奏控制器、单盘驱动这类一次性跑盘工具不入库。
- **有引擎一方的对局到半回合上限按引擎评分判**（2026-10-04 用户定，已实现，`design.md` 第三节 `max_plies`）：到上限时由事后裁判引擎（国际象棋 Stockfish 深度 18、中国象棋 Fairy-Stockfish 深度 16，和事后分析同一口径）评当前局面，一方领先 ≥300 厘兵判该方胜，否则判和；终局原因写「到上限按引擎评分判」，记录里有评分。只用于 real 协议下有引擎一方的对局（棋力评测，也含引擎互下标定），系统提示里那句规则跟着改（不提「引擎」）；模型对模型照旧判和、提示逐字不变。理由：opus max 棋力定位国际象棋 8 盘到上限判和、7 盘 opus 已落后 ≥3 个兵，结论只能给范围。`--cap-rule draw` 可回到判和复现旧批次；旧记录续跑照旧。
- **长时间评测的额度节奏**（2026-10-02 起用户定）：按 5 小时窗口均匀摊开用，给用户自己的工作留余量；具体曲线随用户安排调整，记在当次方案或过程记录里。
- 默认给法：中国象棋只给子力清单；**国际象棋保留 FEN + 字母棋盘**，不按简洁换成只给棋盘，因为只给棋盘就缺了王车易位和吃过路兵的信息。要换得先给棋盘补一行这两样信息，当新档再测。
- 额度：Claude 撞限额就暂停、等重置后续跑；max 这种高耗的实验先定上限。更早的「astra 留给日常用、sol 可当棋手但控制用量」安排已被下述模型选择决定替代；棋手隔离要求仍以项目硬约束为准。
- **模型选择（2026-10-10确认的历史决定）**：sol 实测不如预期，不再测，GPT 棋手改为 astra。同期底稿另记 DeepSeek 不再做实验，只作辅助参考，未单列该决定日期。此处保留当时决定，不新增型号或档位规则；旧批次及 opus 对 sol 的结果仍是有效历史记录。
- Codex 两家（sol、DeepSeek）在局面题（`codex exec` 直调）里会多带用户的全局规范文件（`~/.codex/AGENTS.md`）进上下文，关不掉，当作固定噪声处理；整盘走 llm-chat 后没有这段。
- GPT 棋手请求里挂着的 4 个 code mode 工具不清零（2026-09-28 用户定）：调了也被 codex 拦下、碰不到引擎和文件，程序每轮还查会话记录兜底；llm-chat 那边判断不好处理，不改。
- **模型对模型对弈，双方的思考延续方式保持一致以示公平**（2026-09-30 用户定，`design.md` 第九节「去掉此前思考」）：
  - Claude 对 GPT：codex 这一路做不到去掉此前思考，所以双方都带思考，opus 也带。当时考虑过 Claude 对 DeepSeek 时（DeepSeek 本来就不回传思考）让 opus 也不带，未实施；后来已决定不再做 DeepSeek 实验。
  - 只有评估单个模型的棋力（对引擎等固定对手）时，才用对这个棋手最好的组织方式。
  - 用户总体看法：带着思考才是对的方式——棋手要知道自己以前怎么想，人下棋要规划（比如挖坑等对方跳）。
  - 因此 opus 不带思考对 astra 的 8 盘（`runs/g6-*`，`results/game-opus-drop-vs-astra-1.md`）只作研究结论，不改默认；`drop_thinking` 默认关维持。原「等用户拍板」里「opus 整盘要不要改成不带此前思考」一条就此定了。
- 棋谱阅读器标题画面默认不加（2026-09-30 用户定），作为选项保留：网址参数 `title=1` / 出片 `--title` 开，`--no-title` 等同默认留作兼容。厂商前缀由 `vendor` 参数管（默认补，`vendor=0` 去掉）。

## 当时的下一步（历史快照）

- opus max 棋力定位已完成：方案（4ac6c60）和结论文档都已提交。
- 之后待用户从下面候选里挑，或就此收工。

其他候选方向（按性价比排，代价见总结论文档「下一步」一节）：
1. 修正看杀判分口径，重判已有数据（不调模型）。
2. xhigh 对更强的对手补测棋力上限（国际象棋要推翻「不再测上限」那条）。
3. max 整盘补盘，配更强的对手（很贵，先定额度上限）。
4. 已撤回的旧候选：sol / DeepSeek 接入整盘对局。后续已选择 astra，sol 不再测、DeepSeek 只作辅助参考，见「已拍板」的模型选择决定。

## 当时等用户拍板的事项（历史快照）

- 其他候选方向做不做，或者就此收工。

## 当时的遗留记录（不在此维护）

- 判定门槛「变好 ≥ 6 且变坏 ≤ 1」是按每题 2 遍定的，每题 6 遍时两边差一次就算变好或变坏，「变坏 ≤ 1」太严，待重定。
- 「复述局面」档的提示写着「用和上面棋盘相同的字」，中国象棋新默认没有棋盘；这档默认关着，要跑得先改提示或用 `show=all`。

- 看杀局面只判走后有没有被将杀，引擎评分大跌的作答也记成没亏，看杀上的真实损失被低估（`results/batch3-reason.md`）。
- 跨天续接是否丢思考（P8）仍未测；opus max 棋力定位里多盘等额度 3–17 小时后续下，会话照常接上，但有没有丢思考没单独查。
- 长捉判定是 pyffish 的近似实现，边界没全测（P15）；中国象棋分析器给的引擎最佳着没排除长将、长捉这类禁着，影响估计很小。
- stateless 整盘仍有约 7%–11% 的作答不是中文，和答错的关联样本太少没法查。
- 第一批 session 档的旧记录里每步花费是算重的旧值（`runs/b1-carryover-work/metrics.md` 也是），分析器读时会做差重算，原始记录没改。
- DeepSeek 余额补测时（9/28 20:45）又用完，已定不再充值：国际象棋「只给字母棋盘」只答了 17/21 题、「只给 FEN」11/21 题，各 1 遍；其余 4 档第 2 遍各差 1–5 题。断点保留；原「要补可以接着跑」建议已被不再做 DeepSeek 实验的决定撤回。
- 中国象棋 sol 在只给清单时「谁能吃到谁」昏招偏多（每题 6 遍，3 好 9 坏，区间不含 0，没过门槛）；大失误没跟着变差，默认不改。当时曾提出以后 sol 作主力时再按模型设默认（sol 用全给），该后续安排已被不再测 sol 的决定替代；上述历史实验结果不变。
- 整档重判时中国象棋亏损值会漂几到几十厘兵（引擎一个进程判到底，哈希表带着前面局面的状态），第五批补测前后有 2 条大失误标记翻了；离门槛近的比较要记着这层噪声。
- Codex 升级后要重新抓请求，确认工具数还是 0（0.158.0 已核实为 0）。
- DeepSeek 在 high 下每题 12–21 分钟。
- 局面题用 sol 跑批时，codex 从 WebSockets 退到 HTTPS 的错误提示（「Connection reset by peer」「request timed out」「lookup address」）会被当成工具调用、整批退出（第六批崩了两次、第五批补测三档各崩一次，续跑补齐）；`codex_cli` 只放过了重连提示。
- **安全防护拦截**（Anthropic 那边拦 opus 的回复，标 `[reasoning_extraction]`）：opus 去掉此前思考 +「详细」措辞截断重问 114 次拦 47 次（41%），「详细」已弃用；「不修饰」同样局面 84 次零拦截；「不带思考 + 简短」整盘 8 盘 389 次调用拦 2 次，都一次重答就过（`results/missed-captures.md` 3.4–3.5、`results/game-opus-drop-vs-astra-1.md`）。巅峰对决 opus max 带思考 +「不修饰」8 盘 317 次调用是 0 次（`results/game-opus-max-vs-astra-max-1.md`）；但 opus max 对引擎的棋力定位里，同样带思考 +「不修饰」+ max，被拦 5 次（国际象棋约 2,100 次着法里 3 次，其中一手连拦 2 次；中国象棋 2 次），都是回复正文 `[reasoning_extraction]`，重问后都过了（`results/opus-max-rating.md`）。
- 国际象棋 opus 不带思考执黑两盘，同在第 28 个半回合先写 `a7a5` 被判不合法（a 兵早已走到 a6），下一次改成 `a6a5`；带思考的基线同一局面直接写对。可能是不带思考后「记不住走过什么」的迹象，只此一处（`results/game-opus-drop-vs-astra-1.md`）。
- opus 有一次回复只有一行 `<reasoning_effort>40</reasoning_effort>`、0 思考、没写着法，按认不出记 1 次非法、下一次正常（中国象棋 astra max 盘 1 冒烟第一步，`results/game-opus-vs-astra-max-xq-1.md`）；全部记录里只见过这一次，原因没查。
- DeepSeek 整盘只接通、没冒烟（整盘新协议已跑过 opus 对 sol 两盘）。
