[English](research.en.md) | [简体中文](research.md)

# 研究索引

这里导航 `docs/results/` 的全部 41 篇报告，覆盖 2026-09-25 至 12-31 的实验、复盘和历史数据复算。它们研究的是特定模型、提示和会话条件下的表现，不能合成一个跨棋种、跨档位的总排行榜。

想看哪类证据：

- 思考深度与延续：[第一批深度](results/batch1-depth.md)、[延续对照](results/batch1-carryover.md)、[会话内思考量](results/thinking-in-session.md)、[Argon/Opus 思考量对照](results/thinking-tokens-argon-opus-20261025.md)。
- 送子和漏吃为什么发生：[局面题诊断](results/batch2-capture.md)、[实战失败点重问](results/missed-captures.md)。两者选题和提示不同，错因比例不能直接拼接。
- 局面如何呈现：[第四批](results/batch4-presentation.md) → [跨模型复测](results/batch5-cross-model-presentation.md) → [真实棋手协议复测](results/batch6-real-presentation.md)。
- 输出格式与文本协议稳定性：[历史走法解析审计](move-parsing-audit.md)、[Astra 6.3 max 输出格式 A/B 对照（`json-schema` vs `text`）](results/ab-astra63-max-json-schema-vs-text-chess-20261231.md)。
- 棋力刻度：[Opus Max 对引擎定位](results/opus-max-rating.md)；Argon 的[历史比较](results/argon-high-chess-rating-20261019.md)、[四盘交手](results/argon-vs-agy-opus-high-20261020.md)、Carbon 的[国象四盘交手](results/carbon-vs-agy-opus-high-20261114.md)与[中象四盘交手](results/carbon-vs-agy-opus-high-xq-20261114.md)，以及 [Neon / Carbon / Astra 6.2 国象对称评测](results/neon-carbon-astra-chess-20261119.md)、[Neon / Astra 6.3 国象对称评测](results/neon-vs-astra63-chess-20261217.md)、[Opus 5.6 / Astra 6.3 国象](results/opus56-xhigh-vs-astra63-max-chess-20261230.md)及[中象对称评测](results/opus56-xhigh-vs-astra63-max-xq-20261230.md)、[Neon / Opus 5.6 国象对称评测](results/neon-xhigh-vs-opus56-xhigh-chess-20261231.md)与 [Neon / Astra 6.3 国象复测](results/neon-xhigh-vs-astra63-max-chess-20261231.md)只支持方向与暂定判断。
- 历史阶段总结：[第一轮总结](results/summary-round1.md)以第一至三批为主体，补入第四批局面呈现结论，不是最新总论；其中旧 Maia 人类评级链已被后续报告更正。

## 怎么读条件与样本

以下均按报告当时的条件记录，不用当前默认值改写旧实验。`stateless` 是每步新会话；`session` 是连续会话；`notes` 只把便条带到下一步。`real` 是「模型就是真实棋手」协议，不报将军、威胁或合法着法；早期实验不等同于这个协议。整盘中的标准开局与程序代走的随机开局也应分开看。

型号只写仓内材料能确认的值。部分报告只记 `claude:opus`，本索引保留别名；其中旧 CLI 国际象棋 14 盘 Opus–Astra 和 30 盘评级的 `claude-opus-5-5`，由[后续历史核对](results/argon-high-chess-rating-20261019.md)确认，不据此补全其他批次的型号。`agy:claude-opus-5-5-high` 与旧 CLI 的同名模型、不同 effort，不视为相同计算预算。

“局面数”“作答数”“盘数”分别列出；同题重复、同盘的两方、重复开局都不是独立样本。不同棋种的大失误阈值和看杀口径也不统一，跨表先看原报告定义。旧报告中的拒答重问是历史处理；2026-10-15 起现行规则是拒答立即终止，见 [项目状态](../STATUS.md)。

## 第一至三批：深度、延续与提示（2026-09-25—09-27）

- [第一批 A：思考深度](results/batch1-depth.md)（09-26，两种棋）。`claude-opus-5-5`，Claude CLI，stateless；medium / high / xhigh / max。各 30 局面，每档每题 2 遍，即每棋种每档 60 作答，共 480 作答。较深档位在选定题上总体更好；不是整盘胜率或 Elo 测量，题库有按旧失败点选题的偏差。

- [第一批 B：思考延续](results/batch1-carryover.md)（09-25—26，两种棋）。`claude-opus-5-5`、high；stateless / notes / session；国际象棋对 Maia-1100 各 3 盘，中国象棋对 Fairy-Stockfish nodes=100 各 2 盘，共 15 盘、模型恒执先。另有 37 个计算会话、6 个选择会话的延续对照，共 213 次调用。确认短间隔续接能利用此前思考；整盘中延续不是消除昏招的充分条件，小样本与确定性开局限制比较。

- [第二批块 0：中文提示](results/batch2-0.md)（09-26，两种棋）。`claude-opus-5-5`、xhigh、stateless；每棋种 30 局面 × 3 遍，共 180 作答，与第一批各 60 作答对照。英文比例降至 3.3%；国际象棋解中率上升不能单归因于中文提示，跨天与 CLI 小版本也变了。

- [第二批 A：吃子关系与看杀](results/batch2-capture.md)（09-26，两种棋）。`claude-opus-5-5`、xhigh、stateless、中文；base / selfcheck / threats / legal。中国象棋 30 局面 × 3 遍，国际象棋 21 局面 × 2 遍，每档 90 / 42 作答，共 528。列威胁可减少狭义送子漏吃，未稳定降低总体大失误；合法着法档属于历史辅助条件，不能混同当前 real 协议。此批含后来剔除的 x2-25。

- [第二批 B1 / C：国际象棋棋力与延续](results/batch2-chess-strength.md)（09-26）。`claude-opus-5-5`、xhigh；B1 stateless 16 盘，对随机走子及 Maia-1500 / 1900；C session 对 Maia-1900 8 盘，同种子同执色配对；随机代走 8 半回合。Maia-1900 的 10 盘得分 70%，存在放和与小样本影响；延续的质量收益未达预设门槛。Maia 档名不是人类等级分。

- [第二批 B2：中国象棋棋力](results/batch2-xiangqi-strength.md)（原报告未单列日期，属第二批）。Opus（原文未写完整型号）、xhigh、stateless、中文；随机代走 6 半回合。对 Fairy-Stockfish nodes=30 / 100 各 8 盘，共 16 盘；另列 5 组引擎标定，每组 20 盘。只定位于极低节点阶梯，不换人类段位；深度、语言和开局同时改变，不能将开局送车减少归因于单一变量。

- [第三批 A：写理由](results/batch3-reason.md)（09-26—27，两种棋）。Opus（原文未写完整型号）、xhigh、stateless、中文；base / reason。中国象棋 29 局面 × 3 遍，国际象棋 21 局面 × 2 遍，每档 87 / 42 作答，共 258。写理由便于核对部分错因，未稳定改善着法；看杀只判走后是否被杀，可能低估其他评分损失。

- [第三批 B：Max 整盘，提前停止](results/batch3-maxdepth.md)（09-27，两种棋）。`claude-opus-5-5`、max、stateless；沿用第二批随机开局和对手。计划 16 盘，仅完成国际象棋 4 盘、中国象棋 2 盘，其余 10 盘作废。完成的 6 盘全胜，质量改善只能看方向，不能把未完盘当结果；额度代价很高。

- [第一轮总结](results/summary-round1.md)（09-27，汇总09-25—27，两种棋）。以第一至三批 Opus 的上述样本为主体，并补入第四批局面呈现结论（中国象棋主要对照各 174 作答、国际象棋各 126 作答），没有新增作答或对局。原报告开头的范围说明未同步这一补充。它记录当时“深度最有用、延续次要”的阶段判断；不是最新总论，不覆盖后来真实棋手协议、Astra、Argon 或 Max 评级，旧人类评级链看后续更正。

- [棋力与人群对照](results/rating-reference.md)（09-27，10-03更正；国际象棋，另列围棋与中国象棋资料）。公开资料调研，无新增模型对局；后续引用 Opus Max 30 盘评级。明确作废“Maia-1900 ≈ lichess 1900”链；历史人群分布、平台和盘速各自有边界，中国象棋没有可用的人类刻度。资料快照不代表当前在线分数。

## 第四至六批：呈现方式与接入核验（2026-09-27—09-28）

- [第四批：局面怎么给](results/batch4-presentation.md)（09-27，两种棋）。`claude-opus-5-5`、high、stateless、中文；all / board / pieces / fen，后补 boardpieces。题库为中国象棋 29、国际象棋 21 局面；首轮每档每题 2 遍，共 400 作答；补测部分档 4 遍，合并后中国象棋 all / board / pieces 各 174、boardpieces 116，国际象棋 all / board 各 126 作答，其余保留首轮。中国象棋 pieces 较稳；国际象棋 board 的首轮优势未稳定复现，单给棋盘还缺易位权等信息。

- [第五批：跨模型呈现复测](results/batch5-cross-model-presentation.md)（09-28，两种棋）。`claude-opus-5-5` / `gpt-6-sol` / `deepseek-v4-pro`，均 high、stateless、中文；29 / 21 局面。Opus 复用第四批，次数见该报告；Sol 中国象棋 3 档各 174、国际象棋 3 档各 42 作答；DeepSeek 中国象棋三档 54 / 56 / 57，国际象棋 all / board / fen 为 37 / 17 / 11。支持维持共用默认给法，但不足以作模型绝对排名；DeepSeek 缺题、Codex 多带全局规范、判分有小幅抖动。

- [第五批准备：工具隔离](results/batch5-isolation.md)（09-28，接入核验，无整盘棋）。`gpt-6-sol` 与 `deepseek-v4-pro`，Codex CLI 0.157.1、显式 high、stateless / notes；本机桩抓请求，并各真调 1 次诱导。该配置请求工具数为 0，用户级规范仍进入上下文；DeepSeek 正文曾写工具调用标记但未执行。只证明所测版本、路径与配置，不是以后接入的永久保证。

- [第六批：真实棋手协议给法复测](results/batch6-real-presentation.md)（09-28，两种棋）。Opus（原报告未写完整型号，Claude CLI）与 `gpt-6-sol`，high、stateless、real、不要理由；29 / 21 局面。Opus 中国象棋三档每题 3 遍、国际象棋两档每题 3 遍，共 387 作答；Sol 只做中国象棋三档，每题 2 遍，共 174。默认维持中国象棋 pieces、国际象棋 FEN＋棋盘；不是不报将军绝无影响的普遍证明。

- [llm-chat 三路隔离与思考延续](results/llm-chat-isolation.md)（09-28，接入核验）。Claude `opus`（报告仅记别名）/ `gpt-6-sol` / `deepseek-v4-pro`；Claude、GPT 为 medium，DeepSeek 为 high；共 17 次真调及本机桩核验，无完整对局。Claude / DeepSeek 零工具；GPT 请求残留 4 个工具、执行层禁用，程序另查工具事件。Claude / GPT 能带思考，DeepSeek 此路径只带历史正文。这里的历史诱导不是继续做真实模型探测的操作指南。

## 真实棋手整盘与失败点诊断（2026年9月下旬—10月初）

下列整盘使用标准初始局面、独立连续会话和 real 协议；Opus–Astra 给法为中国象棋子力清单、国际象棋 FEN＋字母棋盘，均走 llm-chat。除了首个 Opus–Sol 批次不写理由，其余写可见理由。样本间开局重复、双方质量一起波动，比分不能直接换算等级分。

- [Opus 对 Sol 首局](results/game-opus-vs-sol-1.md)（原报告未标日历日期，g1批；两种棋）。`claude-opus-5-5` 对 `gpt-6-sol`，双方 xhigh，Opus 恒执先；每棋种 1 盘，共 2 盘，未要求理由、每手最多 4 次非法。两盘均 Opus 将死；主要证明协议跑通，不能据此比较长期棋力。

- [会话里思考量为何少](results/thinking-in-session.md)（原报告未标日历日期，诊断上述g1国际象棋）。Opus / Sol（型号沿上述报告），xhigh；取 12 局面，每家 6 个；session / 新会话 / 旧路径 / 旧协议四条件，分别 2 / 2 / 1 / 2 遍，每家 43 次实际调用。思考量下降主要与连续会话及开局有关，没发现稳定质量下降；不是 token 数与棋力的换算公式。

- [Opus 对 Astra：国际象棋](results/game-opus-vs-astra-1.md)（09-29，三轮）。`claude:opus` 对 `gpt-6-astra`，双方 xhigh、带思考、简短理由；6 盘，Opus 2:4。初轮每手最多 4 次非法、后四盘 3 次。质量差小于比分印象，只能看方向；旧 CLI 的完整 Opus 型号见前述后续核对。

- [Opus 对 Astra：中国象棋](results/game-opus-vs-astra-xq-1.md)（原报告未标完整日期，g3 / g4批）。`claude:opus`（原报告未写服务端型号）对 `gpt-6-astra`，双方 xhigh、带思考、每手最多 3 次非法；4 盘，Opus 4:0。双方都反复漏看“炮隔炮打车”，不能只看比分就认定胜者没有同类缺陷。

- [Opus xhigh 对 Astra Max：国际象棋](results/game-opus-vs-astra-max-1.md)（原报告未标完整日期，g3 / g5批）。`claude:opus` xhigh 对 `gpt-6-astra` max，带思考、简短理由；4 盘，2:2。双方 ACPL 都比另一批低，不能将共同改善全部归于 Astra 调档；完整 Opus 型号由后续历史核对确认。

- [Opus xhigh 对 Astra Max：中国象棋](results/game-opus-vs-astra-max-xq-1.md)（原报告未标完整日期，g5批）。`claude:opus`（原报告未写服务端型号）xhigh 对 `gpt-6-astra` max，带思考；4 盘，2:2。相较双方 xhigh 有 Astra 改善方向，但同盘 Opus 也改善，4 盘不足以隔离调档效果。

- [能吃未吃 / 白送未被吃](results/missed-captures.md)（09-29—30，两种棋）。Opus（原报告未写完整型号）与 `gpt-6-astra`，从 g2—g5 的 17 盘中专挑 14 例失败点；截断会话分叉，每格 4—6 遍，重问主要为 xhigh，一格按实战 max。13/14 例可见理由未体现关键吃子，单独问吃子 26 次全列对；Opus 去掉旧思考在部分例子有改善。是失败点诊断，不能推到所有局面；可见理由也不等于隐藏思考。

- [Opus 去掉此前思考对 Astra](results/game-opus-drop-vs-astra-1.md)（09-30开跑，两种棋）。`claude:opus` 对 `gpt-6-astra`，双方 xhigh，只有 Opus drop_thinking 开、简短理由；各 4 盘，共 8 盘，Opus 比分为国际象棋 3:1、中国象棋 4:0。质量改善有方向、成本增加，但对手也一起改善，不能全归因于删思考；两家思考延续方式不同，研究批次不改变公平对局默认。

- [双方 Max 巅峰对决](results/game-opus-max-vs-astra-max-1.md)（09-30—10-01，两种棋）。`claude:opus` 对 `gpt-6-astra`，双方 max、带思考、plain 理由；各 4 盘，共 8 盘，Opus 为 3:1、4:0，无加赛。小样本只看方向；国际象棋两盘开局前 43 半回合相同，中国象棋一盘 Astra 会话曾自动压缩。国际象棋 Opus 完整型号由后续历史核对确认。

## 对引擎的评级（2026-10-01—10-04）

- [Opus Max 棋力定位](results/opus-max-rating.md)（10-01—03对局，10-04补新规回看；两种棋）。`claude-opus-5-5`、max、llm-chat、连续会话带思考、plain 理由、real；随机代走国际象棋 8 / 中国象棋 6 半回合。国际象棋对 Maia-1900 和 Stockfish 19 限强三档，共 30 盘；中国象棋对 Fairy-Stockfish 14.0.1 节点阶梯，共 37 盘，另有引擎互下标定。国际象棋旧到上限计和版约 lichess Blitz 1910 / Rapid 2020，新规事后回看约 1800 / 1920；这是两种口径的点估计，不是一个置信区间，且原盘没有按新提示重下。中国象棋只给引擎相对位置，不给人类段位。评级刻度可用入库CSV离线复算；全部对局的 `game.pgn`（含每步思考理由、耗时与 token 统计）及引擎复盘 `analysis.jsonl` 已随 `runs/` 入库。

## Argon、Carbon、Neon 与后续比较（2026-10-19—12-31）

- [Argon High 中国象棋自弈](results/argon-high-xiangqi-20261019.md)（10-19）。双方 `gemini:gemini-4-argon-high`、high、agy、独立连续会话、real、plain、子力清单；1 盘，158 半回合、黑胜。复现送车与漏吃，所有着法合法不代表攻防可靠；自弈一盘不能评级或排模型强弱。

- [Argon High 国际象棋自弈](results/argon-high-chess-20261019.md)（10-19）。双方 `gemini:gemini-4-argon-high`、high、agy、独立连续会话、real、plain、FEN＋棋盘；1 盘，85 半回合、白胜。开局和部分攻王有质量，仍有基础占格错误与自信的错误理由；一盘无法区分背谱与计算，也不能从 ACPL 换 Elo。

- [Argon High 与历史模型的暂定定位](results/argon-high-chess-rating-20261019.md)（10-19离线比较，国际象棋）。`gemini-4-argon-high` high，自弈 1 盘，对比旧 `claude-opus-5-5` 与 `gpt-6-astra` 的 14 盘及 Opus Max 评级 30 盘；原表合计 45 盘、60 个棋手侧记录。另补对 agy Opus High 1 盘，不混入原表；10-25及10-31补充保留四盘后的主观中心（Blitz约1700／Rapid约1800）与1600类比的边界，没有新增实验。Blitz 1600—2000 / Rapid 1750—2100 只是选对手的主观范围，不是实测评级、上下界或置信区间。

- [Argon 对 agy Opus High 单盘](results/argon-vs-agy-opus-high-20261019.md)（10-19，国际象棋）。`gemini:gemini-4-argon-high` 对 `agy:claude-opus-5-5-high`，双方 llm-chat→agy、Google额度、high、独立 session、real、plain、标准开局；1 盘，Argon 执白胜。支持有竞争力，不能将未经标定的 agy High 当作旧 CLI Max 评级锚；Opus 上报思考0不能解释成无内部思考。

- [Argon 对 agy Opus High 三盘与四盘合看](results/argon-vs-agy-opus-high-20261020.md)（10-20，连同10-19；国际象棋）。型号及条件同上，三局并发、六个独立会话；新 3 盘 Argon 2胜1负，累计 4 盘 3胜1负。开局高度重复、第三局有异常恢复及用量缺计；累计 ACPL 44.7 / 53.3，不能据比分拟合 Elo 差或认定稳定优势。

- [国际象棋每步思考 token 对照](results/thinking-tokens-argon-opus-20261025.md)（10-25离线复算，覆盖既有9—10月记录）。`gemini-4-argon-high` high、旧 `claude-opus-5-5` high / xhigh / max、`gpt-6-astra` xhigh / max，另单列 agy Opus High。使用自弈 1 盘、Argon对Opus 4 盘、旧交手 14 盘、评级 30 盘及旧High对Maia 3 盘；局面题另列30题、High / xhigh / Max各60作答，不新增实验。Argon完整三盘154步的用量更接近旧xhigh；Max两家token差不是算力或棋力倍数。缺计不填0，agy Opus的220次回复全报0不构成可靠思考量分布。

- [Carbon 对 agy Opus High 四盘与思考量对照](results/carbon-vs-agy-opus-high-20261114.md)（11-14，国际象棋）。`agy:gemini-4-carbon` 对 `agy:claude-opus-5-5`，双方 llm-chat→agy（`1.5.8 acp`）、Google订阅额度、high、独立连续 session、real、plain、标准开局；对称先后手 4 盘（首局单跑、后三局并发），Carbon **4:0** 全部将死，加权 ACPL 18.1 / 35.4，Lichess 大失误 2 / 7（剔除含 1 次 `agy` 内部过滤重试的补第 2 局仍为 3:0、ACPL 17.7 / 35.0）。另附同日 `agy:gemini-4-hydrogen` high 探索自弈（52 半回合）的思考量与通道行为对照：Carbon（221 步均值 2,724.4 / 中位 1,489）与 Hydrogen（正常单次步均值 1,327.1 / 中位 911）均落在旧 CLI Opus `xhigh` 会话量级区间；小样本不拟合 Elo 分差或传递旧 Opus Max 评级。

- [Carbon 对 agy Opus High 中国象棋四盘与思考量对照](results/carbon-vs-agy-opus-high-xq-20261114.md)（11-14，中国象棋）。型号与通道同上，四局并发、独立连续 session、real、plain、子力清单、标准开局；对称先后手 4 盘，Carbon **3:1**（红 2/2、黑 1/2）全部将死，加权 ACPL 50.1 / 56.0，大失误 11 / 14（合并件数 8 / 9；剔除含 12 次 `agy` 过滤重试的第 2 局为 2:1、ACPL 51.7 / 55.1，零重试的第 1、3 局为 2:0、ACPL 51.2 / 67.7）。仅给子力清单下 Carbon 每步思考均值 7,326.5、中位 5,582，升至同日国象约 2.7–3.8 倍并落在旧 CLI Opus `xhigh` 与 `max` 之间，经历 4 次上下文自动压缩均平稳续下无死循环；另记录 `agy 1.5.8 acp` 将内部重试的 `⚠ … blocked by content safety filters` 提示拼入普通文本流并以 `end_turn` 返回的观测现象。

- [英文默认提示词切换与 Opus 防思维链误拦实测](results/english-prompts-filter-mitigation-20261115.md)（11-15，两种棋，提示与安全通道验证）。`agy:claude-opus-5-5`、`high`、llm-chat→agy（`1.5.8 acp`）；分两阶段共 **147 次真实调用**（第一阶段 4 组英文格式 × 10 复杂中局 = 40 次单步语体对照，含落定方案 10 次与对照方案 30 次，均 0 过滤；第二阶段落定的 `--lang en` 连续 `session` 实盘 4 盘共 107 次调用，含 `plain` 105 次与 `off` 2 次，对 `fsf:nodes=200` 与 `stockfish:elo=1800`）。证实单纯直译中文 `plain` 到英文仍有 100% 第一人称验算与 90% 排除列表；改为首句锚定 1–3 句客观第三人称短评（`en_note_first`，正式定为 `--lang en` 默认 `plain`）并收紧 `off` 为单行着法后，落定方案合计 117 次调用（及全部 147 次实测）在 `game.jsonl` 与底层 `agy` transcript 均 **0 次过滤/拒答**，105 次连续 `plain` 回合 **0% 自我更正独白、0% 列表枚举**，两盘中国象棋长局合计 69 步零大失误（ACPL 26.0 / 55.0）；同步补齐 `blocked by content safety filters` 首次即停熔断与 `--lang zh` 历史中文兼容开关。

- [Neon、Carbon 与 Astra 6.2 国际象棋对称评测、计费折算与隐式缓存溯源](results/neon-carbon-astra-chess-20261119.md)（11-19，国际象棋，共 13 盘全部将死完赛）。`agy:gemini-4-neon`（`xhigh`）、`agy:gemini-4-carbon`（`high`）与 `codex:gpt-6.2-astra`（`xhigh` / `max`），独立连续 `session`、`real`、`--lang en`、`plain`、标准开局；含 `agy 1.5.12` 与 `codex-cli 0.167.2` 零工具桩核验（26 段棋手会话 0 工具、0 拒答、0 上下文压缩）。对称四盘三组交手：`Neon xhigh` 对 `Carbon high` **4:0**（执白 2/2、执黑 2/2，加权 ACPL 35.1 / 46.4，Lichess 大失误 8 / 13）、`Neon xhigh` 对 `Astra 6.2 max` **2:2**（各取执白 2 胜，加权 ACPL 40.8 / 41.0，大失误 9 / 9）、`Carbon high` 对 `Astra 6.2 max` **1:3**（加权 ACPL 45.1 / 35.8，大失误 14 / 8）；另附首轮 `Carbon high` 对 `Astra 6.2 xhigh` 单盘白胜（ACPL 22.5 / 47.1；首轮两盘无尾缀目录入库 PGN 头标签已统一补齐为完整型号 `codex:gpt-6.2-astra`）。同步沉淀官方 API 与 Antigravity 同池五模型折算单价表（`Neon` 订阅抵扣 `$1/$0.05/$5` 为 API `$3/$0.15/$15` 的 1/3、同池 `Carbon` 的 2 倍可用量；13 盘 API 合计 `$177.56`、Gemini 池抵扣合计 `$71.92`）及跨轮跳格命中对服务端无粘性多副本隐式缓存的数学溯源。

- [Neon 与 Astra 6.3 国际象棋对称评测、缓存跃升与通道加固实录](results/neon-vs-astra63-chess-20261217.md)（12-17，国际象棋，共 5 盘全部按规则完赛：4 盘将死、1 盘子力不足判和）。`agy:gemini-4-neon`（`xhigh`，`agy 1.5.32`）对 `codex:gpt-6.3-astra`（`max`，`codex-cli 0.178.0`），独立连续 `session`、`real`、`--lang en`、`plain`、标准开局，开赛前经 ACP 零工具握手与本地 HTTP 桩核验，赛后 10 段底层会话全量审计 **0 工具、0 拒答、0 上下文压缩**。因第 1 盘第 36 半回合出现 `codex` 流假死并触发旧版自动重发混入 `<turn_aborted>`，将 G1 单独归档（`0:1`，ACPL 37.3 / 8.8），以干净对称 4 盘（G2–G5）为主榜：`Neon xhigh` **`0.5:3.5`** 负于 `Astra 6.3 max`（执白 0.5/2、执黑 0/2；加权 ACPL 34.4 / 25.4，第 16 手起未定 49.5 / 33.4，Lichess 大失误 4 / 3，三盘胜局 Astra 6.3 均 0 大失误 0 失误）。双方每步思考 token 维持约 5:1 刻度（`3,968.8` vs `805.9`）；`Neon` 隐式缓存命中率由 11-19 的 `59.45%` 跃升至 **`95.63%`**，场均官方 API 折算降至 **`$5.66`**（订阅抵扣 `$1.89`）。随批以 `55d7ab0` 修复 `_UCI` 升变正则误吃尾词，并以 `a267d50` 将 `codex` 整盘会话升级为全量 `fail_closed`。

- [Opus 5.6 (`xhigh`) 对 Astra 6.3 (`max`) 国际象棋对称评测实录](results/opus56-xhigh-vs-astra63-max-chess-20261230.md)（12-30，国际象棋，共 4 盘对称先后手全部按规则完赛：3 盘将死、G1 187 半回合三次重复判和）。`claude:opus`（服务端解析 `claude-opus-5-6`，`xhigh`）对 `codex:gpt-6.3-astra`（`max`，`codex-cli 0.180.0`），独立连续 `session`、`real`、`--lang en`、`plain`、标准开局，8 段底层会话审计 **0 工具、0 拒答、0 上下文压缩**。`Opus 5.6 xhigh` **`2.5:1.5`** 胜 `Astra 6.3 max`（执白 0.5/2、执黑 2/2；加权 ACPL 18.9 / 21.8，第 16 手起未定 25.5 / 28.0，Lichess 大失误 5 / 5；其中 G2 Astra 6.3 `16.1` ACPL 零失误、G3 Opus 5.6 `6.4` ACPL 零瑕疵），双方每步思考均值 `1,647.9` vs `496.7`（约 3.3:1），双边缓存命中 `97.37% / 97.00%`，Opus 标价合计 `$18.12`（场均 `$4.53`）。

- [Opus 5.6 (`xhigh`) 对 Astra 6.3 (`max`) 中国象棋对称评测实录](results/opus56-xhigh-vs-astra63-max-xq-20261230.md)（12-30，中国象棋，共 4 盘对称先后手全部将死完赛）。型号与通道同上，默认 `--show pieces`（仅给 ICCS 子力清单）、`--lang en`、`plain`、标准开局，8 段底层会话审计 **0 工具、0 拒答、0 上下文压缩**。`Opus 5.6 xhigh` **`4:0`** 完胜 `Astra 6.3 max`（红 2/2、黑 2/2；加权 ACPL 31.2 / 64.0，未分胜负 34.2 / 78.3，大失误 2 / 10，Opus 0 非法 vs Astra 4 非法；G2、G4 Opus 均 0 大失误，G4 执黑 ACPL `12.5`），每步思考均值均随中象升至国象的 ~1.7–1.9 倍（`2,795.1` vs `960.6`），双边缓存命中 `92.72% / 93.46%`，Opus 标价合计 `$11.15`（场均 `$2.79`）。

- [Neon (`xhigh`) 对 Opus 5.6 (`xhigh`) 国际象棋对称评测与 `Opus 5.6 max` 探索实录](results/neon-xhigh-vs-opus56-xhigh-chess-20261231.md)（12-31，国际象棋，4 盘对称先后手全部按规则完赛：3 盘将死、G1 154 半回合“疯车”三次重复判和；另单节记录 3 盘未完 `Opus 5.6 max` 探索局）。`agy:gemini-4-neon`（`xhigh`，`agy 1.6.6` ACP）对 `claude:opus`（服务端解析 `claude-opus-5-6`，`xhigh`，经仓内 `llm-chat` 的 `LLM_CHAT_CLAUDE_EXECUTABLE` 外部执行器接口），独立连续 `session`、`real`、`--lang en`、`plain`、标准开局，8 段底层会话审计 **0 工具、0 拒答、0 上下文压缩**。`Neon xhigh` **`3.5:0.5`** 胜 `Opus 5.6 xhigh`（白 1.5/2、黑 2/2；加权 ACPL 25.0 / 37.3，未定 26.2 / 38.6，第 16 手起未定 34.5 / 51.7，Lichess 大失误 5 / 10；G3 Neon 执黑 `7.6` ACPL 零失误、Opus 思考 `29,216` token 走 `31.Rd8??` 步入两步杀；G1 Neon `458` token 快步 `62.a8=Q??` 送入疯车逼和）。双方思考分布对比鲜明（Neon 均值 `3,649.7` / 中位 `1,901.0`，`1.92×` 平坦分布；Opus 均值 `2,343.3` / 中位 `452.5`，`5.18×` 高集中度但 7/10 大失误出自 2.5k–29k 长考），双边缓存命中 `93.98% / 95.76%`，Neon API 折算合计 `$19.97`（订阅池 `$6.66`）、Opus 标价 `$18.06`。报告并客观核验 Neon 疑似新版/A/B 升级假说（4 盘小样本不足以断言），同时归档 3 盘未完 `Opus 5.6 max` 探索局（已通过 `export --unfinished-reason` 导出 `Result "*"` 并完成 Stockfish 19 深度 18 引擎复盘作为**未完探索局**入库 `runs/`，仅入探索折叠区、不计入正式完赛榜与对称番棋主榜；90 步耗 `1,458,281` 思考、`$42.51`，含 ply 28 单步 153k、ply 32 约 256k 撞 5 小时上限 `fail_closed` 及 Astra 6.3 ply 31 23k 循环）并给出暂缓理由。

- [Neon (`xhigh`) 对 Astra 6.3 (`max`) 国际象棋复测、新版假说检验与尾噪实录](results/neon-xhigh-vs-astra63-max-chess-20261231.md)（12-31 午后，国际象棋，4 盘对称先后手全部规则将死完赛）。`agy:gemini-4-neon`（`xhigh`，`agy 1.6.7` ACP，经 2 半回合 `medium` 冒烟核验）对 `codex:gpt-6.3-astra`（`max`，`codex-cli 0.180.0`，经本地 HTTP 桩抓包零工具核验），独立连续 `session`、`real`、`--lang en`、`plain`、标准开局，8 段底层会话审计 **0 工具、0 拒答、0 上下文压缩**。`Neon xhigh` **`1:3`** 负于 `Astra 6.3 max`（白 0/2、黑 1/2；加权 ACPL 35.2 / 25.1，未定 44.0 / 31.5，第 16 手起未定 64.6 / 47.5，`avg_wp_loss` 2.02% / 1.55%，`played_best` 56.1% / 56.9%，Lichess `B/M/I` 6/8/10 对 3/6/10；与 12-17 同对手干净 4 盘合并 8 盘参照 `1.5:6.5`，ACPL 34.8 / 25.3）。回到同对手后 `Neon` 全维度复现 12-17 基线（ACPL `35.2` vs `34.4`、思考均值 `3,983.0` vs `3,968.8`、底层标识 `gemini-4-neon-xhigh`），**未观察到支持全量升级为新一代的证据**，同时实录其极端高方差（G4 执黑 `7.4` ACPL / `0/0/0` / `>30 best% 82.1%` / `24...Rxa3!!` 22.3k 弃半子名局 vs G3 658 tok `22...Qc3+??` 径直送后）；另详录 `Astra 6.3 max` 10 次行尾乱码/控制符尾噪（G3 6 + G2 4，含 2 次撞 `[qrbn]` 触发非法重答与 ply 35 423×`U+FFFD`；另 G4 2 次英文口语尾缀）并讨论文本行尾收敛/EOS 退化工作假说与 JSON 结构化输出。双边缓存命中 `95.33% / 96.18%`，Neon API 折算合计 `$18.79`（订阅池 `$6.26`）、Astra 参照 `6.2` 标价 `$9.16`。

- [GPT-6.3 Astra (`max`) 输出格式 A/B 对照实验（`json-schema` vs `text`）国际象棋实录](results/ab-astra63-max-json-schema-vs-text-chess-20261231.md)（12-31 晚间，国际象棋，4 盘配对随机开局对称自弈：3 盘将死、G2 满 200 半回合按规判和）。双方同为 `responses:gpt-6.3-astra`（`max`，外部 Responses 执行器、`--protocol real`、`--lang en`、独立连续 `session`、`plain`、2 组 `random:8` 种子换边），唯一主动自变量为 `json-schema` 对 `text`。剔除开局后落定步 `240` 对 `238`：`json-schema` **`3.5:0.5`** 胜出（白 `2.0/2`、黑 `1.5/2`；加权全盘 ACPL **`21.4 / 33.2`**，未定 **`22.6 / 36.2`**，`>30` 未定 **`24.1 / 43.7`**，`avg_wp_loss` `1.32% / 2.03%`，`played_best` `55.4% / 47.5%`，Lichess `B/M/I` `4/4/8` 对 `5/9/14`），四盘三种 ACPL（全盘/未定/`>30` 未定）均更低（G4 全盘 `played_best` 为 `46.2%` 对 `47.7%`），未观察到严格 JSON 导致棋力降智；本批 `json-schema` 侧 240 次调用未观察到行尾尾噪，同通道 `text` 侧为 `11/238`（`4.62%`，含 G2 ply 107 溢出 `66,934` 字符并泄漏角色标签伪造下一轮提示），脱离 Codex CLI 后仍复现，说明客户端封装并非异常出现的必要条件。8 段底层持久化会话共 478 轮取得回复的调用（另有 G4 ply 116 的 1 次 TLS `SSLError` 断流失败，共 479 条 `call_started`）均持久化了加密思考输出项，未发现工具调用或拒答项、无上下文压缩（G4 断流经 `fail_closed` 与 1 次 `--retry-uncertain` 零污染恢复）；双边缓存 `97.51% / 97.38%`，参照 `6.2` 标价合计 `$9.10 / $11.43`。小样本只看方向，不宣称普适增益，中象与 Prompt-`json` 对照及是否切换默认格式留待后续决定。

## 仓库里有什么证据

| 入库材料 | 能做什么 | 缺什么 |
|---|---|---|
| [41篇结果报告](results/) | 阅读条件、汇总数字、关键案例及限制 | 正式批次的棋谱、引擎分析与判卷汇总已入库 `runs/`；早期临时目录或截断分叉实验的底层事件流不在库 |
| [正式对局、未完探索局与局面题判卷产物](../runs/) | 直接浏览 **114 个模型对局目录**——111 个正式完赛目录（89 个模型互弈单盘 + 22 个模型对引擎目录 [15 单盘 + 7 多盘批次]，共 **217 盘正式完赛**）+ **3 个独立标注的未完探索单盘目录**（合计 **220 盘棋谱**：132 国际象棋 [129 完赛 + 3 未完] + 88 中国象棋；92 模型互弈 [89 完赛 + 3 未完] + 128 对引擎/随机）——的 `game.pgn`（含每步思考理由、耗时与 token 统计）、`analysis.jsonl` / `analysis-summary.json`（**219 份**：216 正式完赛 + 3 未完探索）、`summary.json` / `summary.md`，以及 9 个正式局面题批次（`quiz-*`，共 50 份 `judged.jsonl`，合计 **123 个目录**：120 个正式目录 + 3 个未完探索目录）的判卷结果 `judged.jsonl` 与 `report.txt` | 不含体积庞大的底层过程事件流 `game.jsonl`、重复的 `record.txt`、纯引擎互弈标定原始对局（结果已在 `games-engines.csv`）及 `.mp4` 录屏 |
| [第一批题库](../data/batch1/)与[第二批题库](../data/batch2/) | 查看选定局面与选题脚本；配合 `runs/quiz-*/judged.jsonl` 核对 9 个正式局面题批次的逐题判卷记录 | 早期未归入 `quiz-*` 正式目录的临时作答不在库；后续报告按各批剔除条件使用题库 |
| [评级战绩与脚本](../analysis/rating/) | 从 `games-engines.csv`、`games-opus.csv`、`human-scale.json` 离线复算评级刻度（`rate.py report`），或直接查看已入库的批次汇总 `runs/zc/summary.md`、`runs/zx/summary.md` | `rate.py export` 重导 CSV 所需的纯引擎标定原始目录不在库（导出后的 CSV 已入库）；`stats.py` 统计每盘花费与墙钟需读取未入库的本机 `game.jsonl` |
| [阅读器 fixtures](../viewer/test/fixtures/) | 测试、演示解析和显示 | 仅供测试演示；查看真实实验对局请直接打开单盘目录 `runs/<tag>/game.pgn` 或多盘批次子目录 `runs/<batch>/<game>/game.pgn` |

评级复算在仓库根运行 `python3 analysis/rating/rate.py report --boot 10`（1.5 秒快检；去掉 `--boot 10` 跑完整 1,000 次自助法抽样约 1.5 分钟），不调用模型或引擎；9 批局面题判卷汇总表可运行 `python3 -m agi_chess.quiz report --batch batch2`（可换 `batch1`、`batch2`、`batch3`、`4p`、`4p2`、`5-ds`、`5-sol`、`6r`、`6r-sol`，0.1 秒出表）。`runs/` 现已随仓入库 **123 个目录（120 个正式目录 + 3 个未完探索局目录）**，含 **220 盘棋谱**（217 盘正式完赛 + 3 盘未完探索）、**219 份引擎逐着复盘 `analysis.jsonl`**（216 正式 + 3 未完）以及 9 批正式局面题判卷结果 `judged.jsonl`；仅体积庞大的底层事件流 `game.jsonl`、纯引擎互弈标定原始目录及录屏 `.mp4` 视频保持被 Git 忽略。

### `runs/` 目录前缀与实验批次速查表

| `runs/` 目录（或前缀） | 类型与规模 | 棋种与对阵 / 实验条件 | 对应报告 |
| --- | --- | --- | --- |
| `g1-c-opus-sol`、`g1-x-opus-sol` | 单盘目录 × 2（2 盘） | 国象 / 中象：Opus `xhigh` vs Sol `xhigh`（`real` 协议首跑，未写理由） | [Opus 对 Sol 首局](results/game-opus-vs-sol-1.md) |
| `g2-c-*` | 单盘目录 × 6（6 盘） | 国象：Opus `xhigh` vs Astra `xhigh`（双方带思考、写理由，2:4） | [Opus 对 Astra：国际象棋](results/game-opus-vs-astra-1.md) |
| `g3-x-*`、`g4-x-*` | 单盘目录 × 4（4 盘） | 中象：Opus `xhigh` vs Astra `xhigh`（双方带思考、写理由，4:0） | [Opus 对 Astra：中国象棋](results/game-opus-vs-astra-xq-1.md) |
| `g3-c-max-*`、`g5-c-max-*` | 单盘目录 × 4（4 盘） | 国象：Opus `xhigh` vs Astra `max`（2:2） | [Opus xhigh 对 Astra Max：国际象棋](results/game-opus-vs-astra-max-1.md) |
| `g5-x-max-*` | 单盘目录 × 4（4 盘） | 中象：Opus `xhigh` vs Astra `max`（2:2） | [Opus xhigh 对 Astra Max：中国象棋](results/game-opus-vs-astra-max-xq-1.md) |
| `g6-c-*`、`g6-x-*` | 单盘目录 × 8（8 盘） | 国象 / 中象：Opus `xhigh`（`drop_thinking=on`）vs Astra `xhigh`（国象 3:1、中象 4:0） | [Opus 去掉此前思考对 Astra](results/game-opus-drop-vs-astra-1.md) |
| `g7-c-*`、`g7-x-*` | 单盘目录 × 8（8 盘） | **巅峰对决**：国象 / 中象 Opus `max` vs Astra `max`（国象 3:1、中象 4:0） | [双方 Max 巅峰对决](results/game-opus-max-vs-astra-max-1.md) |
| `argon-high-*`、`argon-vs-agy-opus-high-*`、`gemini38-*` | 单盘目录 × 7（7 盘） | Gemini Argon High 自弈（中象/国象各 1 盘）、Argon High vs agy Opus High 国象 4 盘（3:1）、Gemini 3.8 Flash High 中象自弈 | [Argon 中象自弈](results/argon-high-xiangqi-20261019.md)、[国象自弈](results/argon-high-chess-20261019.md)、[对 agy Opus 四盘](results/argon-vs-agy-opus-high-20261020.md) |
| `carbon-vs-agy-opus-high-*` | 单盘目录 × 8（8 盘） | Gemini Carbon High vs agy Opus High 国象 4 盘（4:0）、中象 4 盘（3:1） | [国象四盘](results/carbon-vs-agy-opus-high-20261114.md)、[中象四盘](results/carbon-vs-agy-opus-high-xq-20261114.md) |
| `neon-xhigh-vs-carbon-*`、`neon-xhigh-vs-astra-max-*`、`carbon-high-vs-astra-*` | 单盘目录 × 13（13 盘） | 国象（`--lang en`）：Neon `xhigh` vs Carbon `high` 4 盘（4:0）、Neon `xhigh` vs Astra 6.2 `max` 4 盘（2:2）、Carbon `high` vs Astra 6.2 `max` 4 盘（1:3）及 vs `xhigh` 1 盘（1:0） | [Neon / Carbon / Astra 6.2 对称评测](results/neon-carbon-astra-chess-20261119.md) |
| `neon-xhigh-vs-astra63-max-20261217-*` | 单盘目录 × 5（5 盘） | 国象（`--lang en`）：Neon `xhigh` vs Astra 6.3 `max` 干净对称 4 盘主榜（G2–G5，0.5:3.5）与 G1 单列归档（0:1，含 `codex` 中断重发） | [Neon / Astra 6.3 对称评测](results/neon-vs-astra63-chess-20261217.md) |
| `opus56-xhigh-vs-astra63-max-20261230-*`、`opus56-xhigh-vs-astra63-max-xq-20261230-*` | 单盘目录 × 8（8 盘） | 国象 / 中象（`--lang en`）：Opus 5.6 `xhigh` vs Astra 6.3 `max` 国象对称 4 盘（2.5:1.5）与中象对称 4 盘（4:0） | [国象四盘](results/opus56-xhigh-vs-astra63-max-chess-20261230.md)、[中象四盘](results/opus56-xhigh-vs-astra63-max-xq-20261230.md) |
| `neon-xhigh-vs-opus56-xhigh-20261231-*` | 单盘目录 × 4（4 盘） | 国象（`--lang en`）：Neon `xhigh` vs Opus 5.6 `xhigh` 正式对称 4 盘（3.5:0.5） | [Neon / Opus 5.6 对称评测](results/neon-xhigh-vs-opus56-xhigh-chess-20261231.md) |
| `neon-xhigh-vs-astra63-max-20261231-*` | 单盘目录 × 4（4 盘） | 国象（`--lang en`）：Neon `xhigh` vs Astra 6.3 `max` 正式对称复测 4 盘（1:3；同对手 8 盘合并参照 1.5:6.5） | [Neon / Astra 6.3 复测](results/neon-xhigh-vs-astra63-max-chess-20261231.md) |
| `20261231-ab-astra63-max-chess-*` | 单盘目录 × 4（4 盘） | 国象（`--lang en`，`random:8` 配对开局，`responses:` 外部执行器）：Astra 6.3 `max` 输出格式 A/B 对照（`json-schema` vs `text`，3.5:0.5；入探索/对照折叠区） | [Astra 6.3 输出格式 A/B 对照](results/ab-astra63-max-json-schema-vs-text-chess-20261231.md) |
| `opus56-max-vs-astra63-max-20261230-*` | 单盘目录 × 2（2 盘未完探索） | 国象（`--lang en`，`Result "*"` 未完探索局）：Opus 5.6 `max` vs Astra 6.3 `max`（100 / 50 半回合停盘，含 Stockfish 19 深度 18 分析；仅入探索折叠区，不计正式完赛榜） | [Neon / Opus 5.6 评测与 `max` 探索](results/neon-xhigh-vs-opus56-xhigh-chess-20261231.md) |
| `neon-xhigh-vs-opus56-max-20261231-*` | 单盘目录 × 1（1 盘未完探索） | 国象（`--lang en`，`Result "*"` 未完探索局）：Neon `xhigh` vs Opus 5.6 `max`（31 半回合停盘，含 ply 28 153k 长考与 Stockfish 19 深度 18 分析；仅入探索折叠区，不计正式完赛榜） | [Neon / Opus 5.6 评测与 `max` 探索](results/neon-xhigh-vs-opus56-xhigh-chess-20261231.md) |
| `b1-ch-*`、`b1-xq-*` | 单盘目录 × 15（15 盘） | 第一批 B：Opus `high`（`stateless`/`notes`/`session`）对 Maia-1100（9 盘）与 FSF `nodes=100`（6 盘） | [第一批 B：思考延续](results/batch1-carryover.md) |
| `b1`、`b1-session`、`b2` | 多盘批次目录 × 3（40 盘） | 第二批 B1/C 国象（24 盘，对 random / Maia-1500 / Maia-1900）与 B2 中象（16 盘，对 FSF `nodes=30,100`） | [第二批 B1/C 国象](results/batch2-chess-strength.md)、[第二批 B2 中象](results/batch2-xiangqi-strength.md) |
| `b3max-ch`、`b3max-xq` | 多盘批次目录 × 2（6 盘） | 第三批 B：Opus `max`（`stateless`）对引擎（国象 4 盘、中象 2 盘全胜） | [第三批 B：Max 整盘](results/batch3-maxdepth.md) |
| `zc`（30 盘）、`zx`（37 盘） | 多盘批次目录 × 2（67 盘） | **Opus Max 棋力定位**：国象对 Maia-1900 / Stockfish 限强三档；中象对 FSF `nodes=30..1000` 阶梯 | [Opus Max 棋力定位](results/opus-max-rating.md) |
| `quiz-{batch1,batch2,batch3,4p,4p2,5-ds,5-sol,6r,6r-sol}` | 局面题目录 × 9（50 份 `judged.jsonl`） | 第一至六批局面题判卷结果与汇总表（含 `report.txt`，可用 `python3 -m agi_chess.quiz report --batch <名>` 重算） | [第一批 A](results/batch1-depth.md)、[第二批 A](results/batch2-capture.md)、[第三批 A](results/batch3-reason.md)、[第四至六批](results/batch4-presentation.md) |

使用程序见[安装与运行](setup.md)，看棋谱和出视频见[阅读器指南](viewer-guide.md)；当前工作状态与后续待办见[项目状态](../STATUS.md)。实验与维护沿革见[历史记录](history.md)。本索引只导航已有材料，没有追加模型调用、引擎分析或棋力重估。

阅读器技术与历史需求调研见[调研索引](viewer-survey/README.md)；[历史本机录屏经验](viewer-survey/post-studio-recording.md)保留实现取舍，私人原片和外部工具不随仓库提供。内部发帖交接材料已移出工作树，不作为研究或现行操作规范。
