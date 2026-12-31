[English](setup.en.md) | [简体中文](setup.md)

# 安装与运行

先复算已有结果或浏览仓内已入库的 220 盘棋谱（217 盘正式完赛 + 3 盘未完探索局）与样例，再按需要准备规则库、引擎和模型调用环境。前两项不调用模型、不消耗订阅或 API 额度。

本文命令都从仓库根目录运行。研究结论见[研究索引](research.md)，依赖来源与许可见[依赖说明](dependencies.md)，项目入口见 [README](../README.zh-CN.md)。

## 按用途准备环境与命令速查

| 用途 | 直达命令 | 需要什么 | 是否调用模型 |
| --- | --- | --- | --- |
| 浏览正式对局、样例或自己的棋谱 | **免安装在线版**：[精选阅读器](https://xiaohuaxi.github.io/agi-chess/) · [对阵总览榜](https://xiaohuaxi.github.io/agi-chess/series.html) · [全部 220 盘目录](https://xiaohuaxi.github.io/agi-chess/catalog.html)；**本机离线版**：`node viewer/serve.mjs`（打开 `http://127.0.0.1:8765/viewer/`） | 在线版仅需浏览器；本机版另起静态服务，无需构建或 npm 安装 | 否 |
| 复算已入库的评级数字 | `python3 analysis/rating/rate.py report --boot 10`（快检 1.5s；去掉 `--boot 10` 跑完整 1,000 次约 1.5m） | Python 标准库；`analysis/rating/` 的 CSV、JSON | 否 |
| 复算 9 批局面题判卷汇总表 | `python3 -m agi_chess.quiz report --batch batch2`（可换 `batch1`、`batch2`、`batch3`、`4p`、`4p2`、`5-ds`、`5-sol`、`6r`、`6r-sol`） | Python 标准库；`runs/quiz-*/judged.jsonl` | 否 |
| 校验题库与跑 Python 测试 | `python3 data/batch1/select_positions.py check && python3 data/batch2/select_positions.py check && python3 -m unittest discover -s tests -t . -v` | Python、`chess`、`pyffish`；21 项真引擎测试另需本机 `stockfish` 与 `fairy-stockfish`（未装自动 skip） | 否 |
| 零成本试跑首盘对局 | `python3 -m agi_chess play --game chess --tag demo-random --white random --black random --max-plies 20 --seed 42` | Python、`chess`、`pyffish`（0.1 秒生成 `runs/demo-random/game.pgn`） | 否 |
| 按本地记录重导棋谱（含显式导出未完局） | `python3 -m agi_chess export runs/demo-random`（默认拒导未完局；显式导出未完局加 `--unfinished-reason "<公开停盘原因>"`，写入 `Result "*"` 且不改 `game.jsonl`） | Python、`chess`、`pyffish` 及含 `game.jsonl` 的本机对局目录 | 否 |
| 事后引擎逐手复盘与恶手分析 | `python3 -m agi_chess.analyze runs/demo-random`（多盘汇总加 `--table`；输出 `analysis.jsonl` 与 `analysis-summary.json`） | Python 规则库、本机引擎（国象 `stockfish`，中象 `fairy-stockfish`）及含 `game.jsonl` 的对局目录 | 否 |
| 跑阅读器 JS 测试 | `node --test 'viewer/test/*.test.js'` | Node.js；浏览器/录屏测试另需 `playwright-core` 与 Chromium（录屏项另需 FFmpeg），4 项往返测试需 Python 规则库（未装自动 skip） | 否 |
| 把棋谱录成 MP4 | `npm --prefix viewer ci && node viewer/record.mjs runs/g7-c-opus-astra-1 -o /tmp/g7-c-1.mp4 --gap 1.5 --openhold 0.5` | Node.js、`playwright-core`、Chromium、FFmpeg；核对视频另用 FFprobe | 否 |
| 开模型对弈 | `python3 -m agi_chess play --game chess --tag c1 --white claude:opus --black random --effort medium --max-plies 6 --on-limit pause` | macOS / Linux（含 WSL2；`llm_chat.py` 依赖 `fcntl` 与 POSIX 进程组）、Python 规则库、仓内内置 `llm-chat`（`.agents/skills/llm-chat/`）、本地模型 CLI（`claude`/`codex`/`agy`）、[Claude 执行器](#claude-executor)、[Responses 执行器](#responses-executor)或 HTTP API Key（`API_KEY_OPENROUTER` / `API_KEY_DEEPSEEK`）；引擎对手另需引擎 | 是 |

> **运行环境边界**：静态阅读器（`viewer/`）、评级复算（`analysis/rating/rate.py`）与局面题报表（`quiz report`）跨平台可用；模型对弈调用层（`.agents/skills/llm-chat/scripts/llm_chat.py` 使用 `fcntl` 文件锁与 POSIX 进程组管理）面向 macOS 与 Linux（含 WSL2），不支持原生 Windows。

## 免费入门：复算评级与局面题判卷表

```sh
python3 analysis/rating/rate.py report --boot 10   # 约 1.5 秒快速检查运行
python3 analysis/rating/rate.py report             # 完整 1,000 次自助法抽样（约 1.5 分钟）
```

脚本只读入库数据、向终端打印结果，不访问网络、不启动引擎。少量抽样（`--boot 10`）只适合快速验证运行，正式引用置信区间请保留默认的 1,000 次抽样。结果的条件和局限见[评级报告](results/opus-max-rating.md)。`rate.py export` 依赖未入库的纯引擎互弈标定原始目录与底层 `game.jsonl`，新克隆的仓库无需执行它（汇总战绩已入库在 `analysis/rating/games-*.csv`）。

若要从已入库的 9 批局面题判卷文件（`runs/quiz-*/judged.jsonl`，共 50 份）秒级复算各条件下的合法着法率、最佳着法率与大失误率汇总表（同样仅需 Python 标准库）：

```sh
python3 -m agi_chess.quiz report --batch batch2    # 可换 batch1、batch2、batch3、4p、4p2、5-ds、5-sol、6r、6r-sol
```

## 免费入门：浏览正式对局与样例

若只想直接查看已入库的 220 盘棋谱（217 盘正式完赛 + 3 盘未完探索局，或拖入本地 `.pgn` 棋谱），无需克隆仓库或启动本机服务，直接打开 GitHub Pages 在线版即可：

- 在线阅读器首页（含代表局一键直达与中英切换）：<https://xiaohuaxi.github.io/agi-chess/>
- 无引擎对阵总览榜（`series.html`）：<https://xiaohuaxi.github.io/agi-chess/series.html> · 全部 220 盘可筛选目录（`catalog.html`）：<https://xiaohuaxi.github.io/agi-chess/catalog.html>
- 在线直达单盘示例（`files=runs/<tag>`）：<https://xiaohuaxi.github.io/agi-chess/?files=runs/neon-xhigh-vs-carbon-high-20261119&ply=40> · <https://xiaohuaxi.github.io/agi-chess/?files=runs/carbon-vs-agy-opus-high-xq-20261114-3&ply=9>

若需在离线环境浏览、查看本机新跑出的 `runs/<tag>` 对局或验证仓内测试样例，在仓库根目录启动本机静态服务：

```sh
node viewer/serve.mjs
# 默认监听 127.0.0.1:8765；无 Node.js 时可用：python3 -m http.server 8765 --bind 127.0.0.1
```

保持这个终端运行，在浏览器打开（传入对局目录名或 `game.pgn` 会自动伴随加载同目录 `analysis.jsonl` 的恶手标注）：

- 本机空白阅读器（含代表局一键直达入口）：<http://127.0.0.1:8765/viewer/>
- 国际象棋巅峰对局（Opus Max vs Astra Max 第 1 局）：<http://127.0.0.1:8765/viewer/?files=/runs/g7-c-opus-astra-1>
- 中国象棋巅峰对局（Opus Max vs Astra Max 第 1 局）：<http://127.0.0.1:8765/viewer/?files=/runs/g7-x-opus-astra-1>
- 国际象棋 Argon High vs Opus High 第 1 局：<http://127.0.0.1:8765/viewer/?files=/runs/argon-vs-agy-opus-high-20261019>
- 国际象棋等级分锚定局（Opus Max vs Maia-1900）：<http://127.0.0.1:8765/viewer/?files=/runs/zc/maia-1900-s1-w>
- 国际象棋测试样例：<http://127.0.0.1:8765/viewer/?files=/viewer/test/fixtures/chess-sample.pgn>
- 中国象棋测试样例：<http://127.0.0.1:8765/viewer/?files=/viewer/test/fixtures/xq-sample.pgn>

仓库 `runs/` 已随仓包含 114 个模型对局目录——111 个正式完赛目录（共 217 盘）+ 3 个未完探索单盘目录（合计 **220 盘棋谱**）——的 `game.pgn`（包含原记录中各模型步的可见思考理由、耗时与 token 元数据）：其中 **107 个单盘目录**（92 个模型互弈 [89 完赛 + 3 未完] + 15 个单盘模型对引擎 `b1-ch-*`/`b1-xq-*`）可直接传 `/runs/<tag>`（或 `/runs/<tag>/game.pgn`），**7 个多盘批次目录**（`b1`、`b1-session`、`b2`、`b3max-ch`、`b3max-xq`、`zc`、`zx`，共 113 盘）位于二级子目录 `/runs/<batch>/<game>`（如 `?files=/runs/zc/maia-1900-s1-w`）；阅读器会自动请求同目录的 `analysis.jsonl` 叠加恶手徽章（若无则静默忽略）。按空格播放，左右键逐步看；用完在服务终端按 Ctrl-C。服务只绑定本机；若 8765 端口已占用，可用 `node viewer/serve.mjs --port 8000` 换端口并同步修改网址。页面不能直接用 `file://` 打开。更多操作见[棋谱浏览与视频录制](viewer-guide.md)。

阅读器默认中文；在网址后加 `&lang=en` 切换英文，`names=` 可覆盖棋手显示名。具体写法见[阅读器指南](viewer-guide.md)。

## Python 程序、离线测试与零成本试跑

建议使用 Python 3.13；多版本环境可用 `python3.13 -m venv .venv` 明确选择解释器。若安装 `pyffish` 报编译或链接错误，先核对本机 C++ 工具链与 SDK。

仓库提供 `requirements.txt` 用于安装规则库依赖。若要运行对弈程序、导出棋谱或跑 Python 测试，应先在自己选择的 Python 虚拟环境安装规则库（仅复算评级 `analysis/rating`、复算局面题报表 `quiz report` 与本地静态浏览 `viewer/` 无需安装这两个库）：

```sh
python3 -m venv .venv
. .venv/bin/activate
python -m pip install -r requirements.txt
python -c 'import chess, pyffish; print("规则库可导入")'
python -m agi_chess --help
```

`chess` 是代码中 `import chess` 对应的包；中国象棋规则由 `pyffish` 提供，中文记谱已改用仓内自研实现（无需 `cchess`）。`pyffish` 含本机扩展，新平台可能需要编译环境；在 Debian/Ubuntu 上若系统缺少 `venv`（报 `ensurepip is not available`）、编译工具或 Stockfish，可先运行 `sudo apt install python3-venv build-essential python3-dev stockfish`。

无需任何 API Key 或本地引擎，即可用 `random` 棋手在 0.1 秒内跑通首盘完整对局，或用 `--dry-run` 检查真实棋手协议提示词：

```sh
# 双方随机走子试跑 20 个半回合（生成 runs/demo-random/{game.jsonl,record.txt,game.pgn}，可在阅读器打开 ?files=/runs/demo-random）
python -m agi_chess play --game chess --tag demo-random --white random --black random --max-plies 20 --seed 42

# 仅打印系统提示词与第一步用户提示词，不调模型、不写盘（默认英文提示 --lang en；加 --lang zh 查看历史中文提示）
python -m agi_chess play --game xiangqi --tag demo-prompt --dry-run

# 若本机已安装 stockfish 或 fairy-stockfish，可对刚跑出的本地对局运行事后引擎逐手复盘（生成 analysis.jsonl 与 analysis-summary.json）
python -m agi_chess.analyze runs/demo-random

# 按本地 game.jsonl 重导已结束对局的 game.pgn / record.txt（默认拒绝未完局；如确需显式导出未完探索局，传 --unfinished-reason，不改动 game.jsonl）
python -m agi_chess export runs/demo-random
python -m agi_chess export --unfinished-reason "人工暂停示例" runs/<unfinished-tag>
```

> **提示**：`python3 -m agi_chess export` 默认仅导出已结束对局；传入 `--unfinished-reason "<公开停盘原因>"` 时显式授权导出未完局，仅向 `game.pgn`（`[Result "*"]` 与 `[Termination "<原因>"]`）和 `record.txt` 写出，**不修改 `game.jsonl`**（原因不能为空且不能含换行符或中英文括号；已结束对局不能传入该参数）。`python3 -m agi_chess.analyze` 需读取对局目录下的原始 `game.jsonl` 重放落定着法（`--table` 多盘汇总表同样需读取本地 `game.jsonl`）；仓内已入库的 114 个模型对局目录（111 个正式完赛 + 3 个未完探索）均已预先算好并随仓提交了 219 份 `analysis.jsonl` 与 `analysis-summary.json`（216 正式 + 3 未完；恶手字段国际象棋看 `lichess: "Blunder"`，中国象棋看 `cls: "blunder"`），无需重跑引擎即可直接分析或用 `python3 -m agi_chess.analyze runs/g7-c-opus-astra-*` 核对已入库分析摘要。

按需校验题库或运行完整测试（不是试跑首盘的前置步骤）：

```sh
python data/batch1/select_positions.py check
python data/batch2/select_positions.py check
python -m unittest discover -s tests -t . -v
```

`python3 data/batch1/select_positions.py check` 与 `python3 data/batch2/select_positions.py check` 仅依赖上述规则库，离线校验已入库的第一批与第二批局面题（`data/batch1/{xiangqi,chess}.jsonl` 与 `data/batch2/{xiangqi,chess}.jsonl` 的 FEN、行棋方与着法合法性），不启动引擎、不读取 `runs/`。

单元测试（共 472 项）包含 21 项真引擎握手与走子测试。本机未安装 `stockfish` 和 `fairy-stockfish` 时，`unittest -v` 会自动跳过这 21 项测试。引擎是单独安装的程序，不会由 `pip` 提供；它们的许可与规则库分开列在[依赖说明](dependencies.md)。

## 模型对弈：内置 `llm-chat`、本地 CLI 订阅与 HTTP API 配置

整盘对弈默认走 `agi_chess/chat.py` 调用的 `llm-chat` 脚本。**仓库现已在 `.agents/skills/llm-chat/` 内置了完整 `llm-chat`（含 `scripts/llm_chat.py` 与 `scripts/agy_core.py`），`agi_chess/chat.py` 默认直接调用该仓内脚本，外部用户无需再额外等待或安装外部 `llm-chat` skill**（如仍需覆盖脚本路径，可设置环境变量 `AGI_CHESS_LLM_CHAT`，同时兼容 `AGICHESS_LLM_CHAT` 与 `LLMCHESS_LLM_CHAT`）。

`llm-chat` 在整盘对弈中统一驱动三类模型通道：

1. **Agent CLI 订阅通道（主力实验通道）：**
   - **Claude**：默认通过本机 `claude` CLI 调用（如 `--white claude:opus`），可选用[外部执行器](#claude-executor)。
   - **GPT**：通过本机 `codex` CLI 调用（如 `--black codex:astra`）；
   - **Gemini（或经 agy 路由的模型）**：通过本机 `agy` CLI 调用（如 `--white agy:gemini-3.8-flash --effort medium` 或 `agy:claude-opus-5-5-high`）。
   - agy 用哪种登录方式（订阅账号、`modelProvider: "gemini"` + `GEMINI_API_KEY`、`AGY_ADC_AUTH` 等）完全由 agy 自己的配置决定，仓库不做任何判断，只把 agy 自身的配置变量（`GEMINI_API_KEY`、`GOOGLE_GEMINI_BASE_URL`、`AGY_*` 等）原样传给它；key 只留在环境变量里，不进命令行、会话记录和报错文本。agy 只能靠自定义模型条目识别的型号（例如 API key 下的 Gemini 4 Carbon），请写进 agy 自己的 `~/.gemini/antigravity-cli/settings.json` 的 `customModelsConfig`。用 API key 时 Google 按 token 计费，记录里的成本仍为空。
   - 该通道默认使用用户本机已安装并登录的对应 CLI 订阅额度（研发实测版本：`claude 2.1.282`、`codex 0.156.1+`；开工前可用 `claude --version`、`codex --version`、`agy --version` 检查版本，并用 `python3 -m agi_chess play --game chess --white claude:opus --black random --dry-run` 离线核对提示生成）。正式开盘前检查双方所需 CLI 与 API Key；配置错误退出码为 2，不先调用任何一方；此检查不验证登录、额度或线上型号可用性。缺 CLI 时给出保留其他参数的 OpenRouter 命令模板，模板保留已知厂商名（`anthropic` / `openai` / `google`），须把 `<model-id>` 等占位项换成已确认的具体值；程序不猜型号、不自动安装或登录 CLI，也不自动换渠道。

2. **HTTP API 通道（DeepSeek 及 OpenRouter）：**
   - 显式 `openrouter:<vendor>/<model-id>` 选择另行收费的 API 渠道，包括 Claude/GPT（厂商名 `anthropic` / `openai`）；型号须自行确认。原有 `claude:` / `codex:` 写法仍走 CLI 通道，此 API 入口只支持 `real`。
   - 支持设置环境变量 `API_KEY_OPENROUTER`（或别名 `OPENROUTER_API_KEY`）以及 `API_KEY_DEEPSEEK`（或别名 `DEEPSEEK_API_KEY`）。
   - **自动回退机制**：运行 `deepseek:flash`（`deepseek-flash`）或 `deepseek:v4-pro`（`deepseek-v4-pro`）时，若设置了 `API_KEY_DEEPSEEK`（或 `DEEPSEEK_API_KEY`），则直连 DeepSeek 官方 API；若只有 `API_KEY_OPENROUTER`（或 `OPENROUTER_API_KEY`）而没有配置 DeepSeek 官方 Key，`llm-chat` 会自动通过 OpenRouter 访问 DeepSeek 模型（`deepseek-flash` → `deepseek/deepseek-v4.1-flash`，`deepseek-v4-pro` → `deepseek/deepseek-v4-pro`），无需单独申请 DeepSeek 官方 Key。

3. **外部 Responses 执行器通道（`responses:<完整模型名>`）：**
   - 仅支持仓内 `llm-chat` 的 `--protocol real` 整盘对弈，通过环境变量 `LLM_CHAT_RESPONSES_EXECUTABLE` 指向自备可信执行器走无状态零工具 Responses 后端，支持跨轮加密思考延续、`--drop-thinking on|off` 与原生 `--output-format json-schema`；须写具体完整模型名（如 `responses:gpt-6.3-astra`），不接管也不静默回退到 `codex:`，详见[外部 Responses 执行器](#responses-executor)。

`--dry-run` 离线生成提示，不需要模型 CLI 或 API Key。自定义 `AGI_CHESS_LLM_CHAT` 只检查脚本存在，后端要求由该脚本负责。续跑固定记录中的后端，包括 DeepSeek 直连与 OpenRouter 的区别；应恢复原渠道配置，不能切换渠道续跑。

新对局统一用 `agy:`，`gemini:` 仅保留旧记录续跑。推荐 `--white agy:gemini-3.8-flash --effort medium`。仍接受 `gemini-3.8-flash-medium` 等完整 slug，但尾缀必须与该方最终 effort 一致，否则开盘前拒绝。`--effort` 给双方默认值，`--w effort=...` / `--b effort=...` 覆盖单方；不同厂商的同名档位不代表相同算力。

默认整盘协议（`--protocol real`，含 `play` 与 `batch run`）默认采用**英文提示词（`--lang en`）**，其中 `--reason plain` 请模型在 `Move: <坐标>` 前写出 1–3 句客观第三人称局面短评；传 `--lang zh` 可切回历史中文提示词，传 `--reason off` 则只输出单行着法（`Move: <坐标>`），也可用 `--w` / `--b`（`lang=...`、`reason=...`）按方单设；`resume` 会自动沿用对局 `config` 里记录的语言。

回复输出格式可通过 `--output-format {text,json,json-schema}` 控制（只在 `--protocol real` 下可用，默认仍为 `text`；单方覆盖统一用 `--w output_format=...` / `--b output_format=...`，`batch run` 支持 `--output-format` 与 `--set output_format=...`）：`text` 维持现有自由文本；`json` 为跨全部后端对称的 Prompt 级严格 JSON（按 `reason → note → move` 字段顺序，允许剥离整段唯一外层 markdown 围栏并记录审计）；`json-schema` 在完全相同的提示与字段校验上向底层传递原生严格 JSON Schema，首版仅支持 `responses:` 后端（其他后端在开盘前明确拒绝、不静默升降档），且严拒任何代码块围栏（出现即按通道契约异常停盘核查）。JSON 模式下不支持 `recite=on`。

所有支持计费统计的后端均可按需使用可选预算软上限：`play` / `resume` 传 `--budget-usd <美元>`（不落盘进 `config`），`batch run` 传 `--game-budget-usd <美元>`（透传至各盘、不落盘进 `batch.json`）。程序只按本次运行新增的已知单轮费用累加（Claude 为标价估算、OpenRouter 为真实计费，未报价格的后端按 `0` 计；后端返回非有限/负费用时主动暂停），在两步之间达到或超过上限时优雅暂停（退出码 `3`），不打断已开始的半回合。单盘运行与等待额度期间会对对局目录持有 `.run.lock` 互斥锁，阻止并发 `resume` 误重发。

<a name="claude-executor"></a>

### 可选的 Claude 执行器

使用仓内 `llm-chat` 跑 `--protocol real` 整盘对弈时，可将 `LLM_CHAT_CLAUDE_EXECUTABLE` 设为自备可信执行文件的绝对路径，让 `claude:` 棋手通过它调用 Claude。若在远端执行，本机无需安装 `claude`。设为空值或无效路径会报错，不会回退。

Claude 棋手使用旧协议、直调、局面题、自定义 `AGI_CHESS_LLM_CHAT` 脚本或 `--drop-thinking on` 时，请先取消设置此变量。经 `agy:` 或 `openrouter:` 选择的 Claude 型号不受影响。

- 按[执行器约定](../.agents/skills/llm-chat/SKILL.md#routing)接收 Claude 的 `-p` 参数与标准输入，向标准输出返回 JSON。执行端须沿用会话 ID、保持工作目录为空、禁用工具，并按浮点秒数解析和执行 `LLM_CHAT_TIMEOUT`（如 `600.0`）。
- 在执行端检查 Claude 会话记录。若 `type` 为 `user` 的记录中，`message.content` 包含 `safeguard` 或 `flagged`（不区分大小写），即使之后有正常答复，也须返回 `is_error: true` 和 `stop_reason: "refusal"`。
- 执行失败时，`llm-chat` 从执行器的标准错误中只提取独占一行的 `RUN_ID=<32 位小写十六进制数>`。其他诊断请在执行端查看。
- 单盘与批次续跑均须沿用原执行器和目标环境。程序核对解析后的执行器路径摘要，旧 Claude 记录沿用默认本机 CLI。
- 断线后远端请求可能仍在执行。结果不确定时停盘，不重发，`resume --retry-uncertain` 也无法解锁；若有 `RUN_ID`，用它核查原请求。仅当仓内 `llm-chat` 对外部执行器返回的完整 JSON 确认零产出、无工具/无拒答、纯限流诊断的结构化 `rate_limit`（`category/kind/source: "rate_limit"`、退出码 `1`、`is_error: true`、`api_error_status: 429`、`safety_stops: 0` 且本轮 `usage` 全零、未增费用）时，对弈程序先落盘 `call_limit` 核销该次调用，再按 `--on-limit wait|pause` 等待解除后重发本次原提示或优雅暂停供普通 `resume`。

<a name="responses-executor"></a>

### 可选的外部 Responses 执行器（`responses:`）

使用仓内 `llm-chat` 跑 `--protocol real` 整盘对弈时，可将 `LLM_CHAT_RESPONSES_EXECUTABLE` 设为自备可信执行文件的绝对路径，配合显式棋手前缀 `responses:<完整模型名>`（如 `responses:gpt-6.3-astra`，不接受模糊短名，不接管也不回退 `codex:`）调用无状态零工具 Responses 后端。设为空值或无效路径会直接报错退出，不支持 `legacy`、局面题或自定义 `AGI_CHESS_LLM_CHAT` 脚本。

执行器与仓内 `llm-chat` 遵循协议中立的 **JSON stdin → JSON stdout v1 契约**（`protocol_version: 1`；仅接收隔离基础环境变量、`XDG_*` 目录及整数秒 `LLM_CHAT_TIMEOUT`，不透传 API Key 或执行器路径，外层 `llm-chat` 额外留 `20s` 宽限期）：

- **`action: "call"`（单轮调用）**：stdin 传入 `model`、`effort`、`system`、`prompt`、`session_id`（调用方预生成并持久化）、`resume`、`sessions_dir`（指向对局目录 `.llm-chat/responses-sessions`）、`expected_turn`（1-based 强校验）、`drop_thinking`（`false` 跨轮保留加密思考延续，`true` 仅当前轮思考不回放历史思考）、`json_schema`（`null` 或严格 JSON Schema 对象）与 `timeout`。成功（exit `0`）必填字段包括 `protocol_version: 1`、`ok: true`、原样返回的 `session_id`、`session_committed: true`、`turn`、`text`、`model`，可选返回 `response_id`、`policy_warning` 与 `usage`（`input_tokens` 含缓存、`output_tokens` 含思考、未上报字段填 `null`）；失败（非 `0` 退出）输出结构化 `ok: false`、`error_kind`（`refusal` / `tool` / `circuit_open` / `timeout` / `schema_error` / `session_conflict` / `storage_error` / `auth` / `rate_limit` / `backend`）、`dispatched`、`session_committed`、`committed_turn` 与脱敏 `message`。
- **`action: "inspect_session"`（纯本地只读核查，0 网络请求）**：接收 `sessions_dir` 与 `session_id`，成功（exit `0`）必填返回 `protocol_version: 1`、`ok: true`、原样返回的 `session_id`、`exists`（bool）与已提交 `turns`（非负整数）；文件损坏或不可读返回 `ok: false, error_kind: "storage_error"`，阻断 `--retry-uncertain`。
- **`action: "preflight"`（开盘前纯本地轻量核查，0 LLM 请求）**：接收 `model` 与 `effort`，校验通道与凭据就绪；若执行器熔断器开启（`error_kind: "circuit_open"`），程序安全暂停（退出码 `3`，不误记拒答或配置错误）。
- **安全隔离与恢复契约**：执行端须严格零工具隔离、不泄露凭据明文，并在断流/异常分支中保持工具与拒答证据严格优先。开盘前与续跑时校验 `responses_executor_sha256`（对解析后的执行器真实路径、零字节分隔符与文件内容联合求 SHA-256，可同时拦截换路径与原地修改文件），续局须沿用原执行器。`responses:` 归入 `fail_closed` 后端（0 自动重发）；仅当 `inspect_session` 证实底层会话未提交当轮且无工具、拒答、外层超时或未落盘合法着法时，`resume --retry-uncertain` 方可显式授权重发。

### 配置与运行示例

```sh
# 方式一：使用已登录的本机 CLI（如 claude / codex / agy）对弈随机对手（短冒烟）
python -m agi_chess play --game chess --tag my-first-game --white claude:opus --black random --effort medium --max-plies 6 --on-limit pause

# 方式二：使用 DeepSeek 官方 API Key 或 OpenRouter API Key 运行整盘对弈（DeepSeek 思考档位支持 low / high / max）
export API_KEY_DEEPSEEK="sk-..."        # 或使用同义变量 DEEPSEEK_API_KEY
# 若无 DeepSeek 官方 Key，仅配置 OpenRouter 即可自动路由 deepseek:flash / deepseek:v4-pro：
export API_KEY_OPENROUTER="sk-or-..."   # 或使用同义变量 OPENROUTER_API_KEY
python -m agi_chess play --game chess --tag ds-smoke --white deepseek:v4-pro --black random --effort low --max-plies 6 --on-limit pause

# 方式三：使用外部 Responses 执行器与结构化输出（含单方 A/B 对照写法）
export LLM_CHAT_RESPONSES_EXECUTABLE="/abs/path/to/your-responses-executor"
python -m agi_chess play --game chess --tag resp-json-smoke \
  --white responses:gpt-6.3-astra --black responses:gpt-6.3-astra \
  --effort medium --w output_format=json-schema --b output_format=text \
  --max-plies 6 --on-limit pause

# 跨后端 Prompt 级严格 JSON（适用于 claude: / codex: / agy: / openrouter: / deepseek: / responses:）
python -m agi_chess play --game chess --tag prompt-json-dry \
  --white claude:opus --black random --output-format json --dry-run
```

可用型号、额度与收费由账号和服务决定；本仓库不提供账号、凭据或额度。请注意 DeepSeek 在两种运行模式下的配置差异：
- **整盘对弈模式**（`python3 -m agi_chess`）：由仓内 `.agents/skills/llm-chat/` 通过 HTTP 直连 DeepSeek 官方 API 或 OpenRouter，**只需设置 `DEEPSEEK_API_KEY`（`API_KEY_DEEPSEEK`）或 `OPENROUTER_API_KEY`（`API_KEY_OPENROUTER`）环境变量，无需安装 Codex CLI**。
- **历史无状态局面题模式**（`python3 -m agi_chess.quiz`）：仍按原路径直调 `claude` 或 `codex exec`；其中 DeepSeek 走 Codex CLI profile，默认读取 `$CODEX_HOME/deepseek.config.toml`（未设 `CODEX_HOME` 时为 `~/.codex/deepseek.config.toml`）还原供应商与模型目录配置，也可通过环境变量 `AGI_CHESS_DEEPSEEK_CONFIG`（兼容 `AGICHESS_DEEPSEEK_CONFIG` 与 `LLMCHESS_DEEPSEEK_CONFIG`）覆盖配置文件路径。

  示例中的运行命令请使用独立输出目录，保留 `--batch batch2` 选择题库：

  ```sh
  python3 -m agi_chess.quiz run --game chess --batch batch2 --out runs/quiz-deepseek-demo --ids c2-01 --efforts medium --reps 1 --model deepseek
  ```

  每次新实验换一个 `--out`；后续 `judge` / `report` 使用相同的 `--out`。默认的 `runs/quiz-batch2` 已有公开判卷数据，新克隆缺少原始作答，程序会拒绝向其中追加实验。

  无凭据最小配置模板示例：

  ```toml
  # ~/.codex/deepseek.config.toml（仅在运行 quiz --model deepseek 时需要；整盘对弈无需此文件）
  model = "deepseek/deepseek-v4-pro"
  model_provider = "openrouter"
  model_catalog_json = "~/.codex/deepseek-models.json"

  [model_providers.openrouter]
  name = "OpenRouter"
  base_url = "https://openrouter.ai/api/v1"
  env_key = "OPENROUTER_API_KEY"
  wire_api = "chat"
  ```

  配套的模型目录最小模板 `~/.codex/deepseek-models.json`（须保留 `codex exec` 反序列化 `ModelInfo` 所需的基础字段）：

  ```json
  {
    "models": [
      {
        "slug": "deepseek/deepseek-v4-pro",
        "shell_type": "shell_command",
        "tool_mode": null,
        "multi_agent_version": "v2",
        "experimental_supported_tools": [],
        "apply_patch_tool_type": "freeform",
        "supported_reasoning_levels": [{"effort": "low"}, {"effort": "medium"}, {"effort": "high"}]
      }
    ]
  }
  ```

先看 CLI 帮助与[对弈协议](design.md)第九节。上面的 `--max-plies 6` 配 `random` 对手只是短冒烟，不用于评测棋力。每盘用新的 `--tag`，输出写入 `runs/<tag>/`（新建本地运行目录默认仅入库指定的已提交正式批次，底层 `game.jsonl` 被 git 忽略）。真实评测条件与停止规则见设计文档；不要给模型棋手开放引擎或规则库工具。工具调用或明确的防思维链泄露类拒答应立即停盘分析，不自动重问续跑；`agy`、`codex` 与 `responses` 整盘会话调用失败默认停盘锁续跑（`codex` 与 `responses` 为 0 次自动重发；检出 `<turn_aborted>`、底层已提交失步、外层超时或合法着法未落盘时禁止 `--retry-uncertain` 解锁）。

若改用引擎对手，国际象棋支持 Stockfish（如 `--black engine:stockfish:elo=1900` 或 `engine:stockfish:nodes=1000`），或 lc0 配 Maia 权重（如 `--black engine:maia-1500`；权重默认在 `~/.local/share/maia/maia-1100.pb.gz` 等文件中，仓库不提供）。中国象棋使用 Fairy-Stockfish，棋手标识符写为 `engine:fsf`（默认 `nodes=1000`，可指定节点数或深度，如 `--black engine:fsf:nodes=100` 或 `engine:fsf:depth=10`）。引擎按环境变量（`STOCKFISH`、`LC0`、`FAIRY_STOCKFISH`）、`PATH` 以及 `~/.local/bin`、`/usr/games`、`/usr/local/games`、`/usr/local/bin`、`/usr/bin`、`/opt/homebrew/bin` 顺序查找。引擎只当对手或事后裁判，不替模型选着。

## 阅读器测试与录制

纯网页浏览不需要 Node.js、Chromium 自动化或 FFmpeg。只有开发测试和录制才需要额外工具（在仓库根目录执行 `npm --prefix viewer ci`，并准备 Chromium 与 `ffmpeg`，如执行 `node viewer/node_modules/playwright-core/cli.js install --with-deps chromium` 以安装与锁定版本 `playwright-core==1.58.2` 配套的浏览器，或使用系统安装的 `chromium` / `google-chrome-stable` 与 `ffmpeg`；在 Linux 服务器/无桌面环境录屏或截图时还需安装中文字体，如 Ubuntu/Debian：`sudo apt install fonts-noto-cjk fonts-arphic-ukai`，否则中国象棋棋盘上的汉字棋子会显示为方块）；安装及操作见[棋谱浏览与视频录制](viewer-guide.md)。

```sh
node --test 'viewer/test/*.test.js'   # 引号通配需 Node 22+；Node 18/20 请去掉单引号运行 node --test viewer/test/*.test.js
```

JS 测试会校验阅读器解析、界面展示与已入库 `runs/` 下全部 220 盘棋谱（217 盘正式完赛 + 3 盘未完探索）的 `game.pgn`，并说明跳过的项目：纯 JS 与棋谱回归无需额外依赖；未安装 `playwright-core`/Chromium（录屏项另需 FFmpeg）或未安装 Python 规则库时，浏览器/录屏测试与 4 项 Python 往返测试会按缺失项自动跳过；安装依赖并具备 Chromium、FFmpeg 与 Python 规则库后全部 146 项通过（80 项纯 JS 与棋谱回归 + 62 项浏览器/录屏 + 4 项 Python 往返，0 fail / 0 skip；具体项数见[阅读器设计](viewer.md)）。跳过不表示该部分已验证。
