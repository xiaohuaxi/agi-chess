[English](viewer-guide.en.md) | [简体中文](viewer-guide.md)

# 棋谱浏览与视频录制

阅读器直接读取 PGN：国际象棋用标准 PGN，中国象棋用 xqbase PGN。可以直接浏览随仓入库的 220 盘模型棋谱（217 盘正式完赛 + 3 盘未完探索局；107 个单盘目录 `runs/<tag>/game.pgn` [104 正式 + 3 未完] 与 7 个多盘批次子目录 `runs/<batch>/<game>/game.pgn`）、测试样例和自己的棋谱，不需要模型账号或棋类引擎。

阅读器默认中文，页面顶栏与空白首页可直接一键切换中英文（也可在网址加 `lang=en`）。安装总览见[安装与运行](setup.md)，实现与完整参数说明见[阅读器设计](viewer.md)，素材与工具许可见[依赖说明](dependencies.md)。

## 免安装在线浏览（GitHub Pages）

若只想查看仓库已入库的 220 盘棋谱（217 盘正式完赛 + 3 盘未完探索局，或拖入自己的本地 `.pgn` 棋谱），无需克隆仓库或启动本地服务，直接在桌面或手机浏览器打开在线棋谱站即可（三页顶栏互通，传入对局目录名会自动叠加同目录 `analysis.jsonl` 的逐着引擎评分、最佳着与恶手标注）：

- **[精选阅读器首页](https://xiaohuaxi.github.io/agi-chess/)**（[English UI](https://xiaohuaxi.github.io/agi-chess/?lang=en)）：内置代表局一键直达、本地 `.pgn` 拖放与中英切换。
- **[无引擎对阵总览榜（`series.html`）](https://xiaohuaxi.github.io/agi-chess/series.html)**（[中国象棋分栏 `?variant=xiangqi`](https://xiaohuaxi.github.io/agi-chess/series.html?variant=xiangqi) · [English](https://xiaohuaxi.github.io/agi-chess/series.html?lang=en)）：按棋种与可比实验条件分列展示 17 组无引擎对称番棋主榜、12 组探索/对照折叠区（含未完探索与输出格式 A/B 对照，不计跨模型主榜比分）、三模型循环赛摘要、引擎标定锚点及经典名场面直达入口。
- **[全部 220 盘可筛选目录（`catalog.html`）](https://xiaohuaxi.github.io/agi-chess/catalog.html)**（[批次直达示例 `?batch=zc`](https://xiaohuaxi.github.io/agi-chess/catalog.html?batch=zc) · [未完探索合集 `?batch=opus56-max-exploration`](https://xiaohuaxi.github.io/agi-chess/catalog.html?batch=opus56-max-exploration) · [English](https://xiaohuaxi.github.io/agi-chess/catalog.html?lang=en)）：收录全部 217 盘正式完赛对局与 3 盘独立标注的未完探索局，支持按棋种、对阵类别（模型互弈 / 对引擎或随机走子）、模型胶囊与关键词组合筛选；从总览榜或目录页点进阅读器看谱后，顶栏可一键带筛选上下文返回原页面。
- 代表局与关键失误现场直达：
  - [国际象棋 · GPT-6.3 Astra `max` vs Gemini 4 Neon `xhigh`（复测第 4 局，第 48 半回合 `24...Rxa3!!` 22.3k 深思弃半子 / Neon 7.4 ACPL `0/0/0`）](https://xiaohuaxi.github.io/agi-chess/?files=runs/neon-xhigh-vs-astra63-max-20261231-4&ply=48)
  - [国际象棋 · Claude Opus 5.6 `xhigh` vs Gemini 4 Neon `xhigh`（第 3 局，第 61 半回合 `31.Rd8??` 29k 长考送两步杀 / Neon 7.6 ACPL）](https://xiaohuaxi.github.io/agi-chess/?files=runs/neon-xhigh-vs-opus56-xhigh-20261231-3&ply=61)
  - [国际象棋 · Gemini 4 Neon `xhigh` vs Carbon `high`（第 1 局，第 40 半回合 `20...Re8??` 现场）](https://xiaohuaxi.github.io/agi-chess/?files=runs/neon-xhigh-vs-carbon-high-20261119&ply=40)
  - [国际象棋 · GPT-6.2 Astra `max` vs Gemini 4 Neon `xhigh`（第 4 局，`59.Qhd5#`，Astra 11.7 ACPL 零大失误）](https://xiaohuaxi.github.io/agi-chess/?files=runs/neon-xhigh-vs-astra-max-20261119-4)
  - [中国象棋 · Opus 5.5 `high` vs Gemini 4 Carbon `high`（第 3 局，第 9 半回合 `5.车九平八??` 炮隔炮打车）](https://xiaohuaxi.github.io/agi-chess/?files=runs/carbon-vs-agy-opus-high-xq-20261114-3&ply=9)
  - [国际象棋巅峰对局（Opus Max vs Astra Max 第 1 局）](https://xiaohuaxi.github.io/agi-chess/?files=runs/g7-c-opus-astra-1)
  - [中国象棋巅峰对局（Opus Max vs Astra Max 第 1 局）](https://xiaohuaxi.github.io/agi-chess/?files=runs/g7-x-opus-astra-1)
  - [国际象棋等级分锚定局（Opus Max vs Maia-1900）](https://xiaohuaxi.github.io/agi-chess/?files=runs/zc/maia-1900-s1-w)

仓库 `runs/` 目录包含 114 个模型对局目录——111 个正式完赛目录（共 217 盘）+ 3 个未完探索单盘目录（合计 **220 盘棋谱**）——的 `game.pgn`：其中 **107 个单盘目录**（92 个模型互弈 [89 完赛 + 3 未完] + 15 个单盘模型对引擎 `b1-ch-*`/`b1-xq-*`）可直接写成 `runs/<tag>`，**7 个多盘批次目录**（`b1`、`b1-session`、`b2`、`b3max-ch`、`b3max-xq`、`zc`、`zx`，共 113 盘）位于二级子目录 `runs/<batch>/<game>`（如 `runs/zc/maia-1900-s1-w`）。将在线网址中的 `files=` 替换为任意目录路径即可直接查看该盘棋谱、模型思考理由与引擎恶手徽章。

## 本地离线运行、查看自跑新对局与测试样例

在离线环境、查看本机新跑出的本地对局（`runs/<tag>`）、浏览仓内测试样例（`viewer/test/fixtures/*.pgn`）或准备录制 MP4 视频时，在仓库根目录启动本机静态服务：

```sh
node viewer/serve.mjs
# 默认监听 127.0.0.1:8765；无 Node.js 时可用：python3 -m http.server 8765 --bind 127.0.0.1
```

打开下面任一本机网址：

- [本机阅读器首页（含代表局一键直达入口）](http://127.0.0.1:8765/viewer/)
- [本机打开正式对局示例（Opus Max vs Astra Max 第 1 局）](http://127.0.0.1:8765/viewer/?files=/runs/g7-c-opus-astra-1)
- [国际象棋测试样例](http://127.0.0.1:8765/viewer/?files=/viewer/test/fixtures/chess-sample.pgn) · [中国象棋测试样例](http://127.0.0.1:8765/viewer/?files=/viewer/test/fixtures/xq-sample.pgn)
- [两种棋样例连播](http://127.0.0.1:8765/viewer/?files=/viewer/test/fixtures/chess-sample.pgn,/viewer/test/fixtures/xq-sample.pgn&autoplay=1)

当路径指向 `game.pgn`（或目录简写）时，阅读器会自动尝试请求同目录的 `analysis.jsonl` 并严格校验叠加引擎恶手/失误/不精确徽章（若无则静默忽略，也支持用逗号显式传入多个文件）。本机服务须从仓库根目录启动，只绑定 `127.0.0.1`；结束时回终端按 Ctrl-C。8765 被占用时可用 `node viewer/serve.mjs --port 8000` 换端口并修改网址。页面使用浏览器模块，不能用 `file://` 直接打开，无需构建，也不用先跑 `npm ci`。

## 交互操作、拖入自己的棋谱与深链接分享

打开[在线阅读器](https://xiaohuaxi.github.io/agi-chess/)或本机 <http://127.0.0.1:8765/viewer/>，可直接点击页面上的内置代表局，或把自己的 `.pgn` 文件（可连带对应的 `analysis.jsonl`）拖进页面（文件在浏览器本地解析，不会上传）。多个文件按文件名排序连播；若想控制顺序，可以在文件名前加 `01-`、`02-`。

| 操作 | 快捷键 |
| --- | --- |
| 上一步 / 下一步 | ← / → |
| 播放 / 暂停 | 空格（焦点在按钮、折叠项或进度条上时保留控件原生交互） |
| 本盘开头 / 末尾 | Home / End |
| 上一盘 / 下一盘 | PgUp / PgDn |

- **桌面双栏与手机端纵向堆叠**：全站固定采用暗色护眼主题，棋手条思考 token 采用双轨定宽槽位，消除 `+0` 闪烁并保持上下累计右缘对齐。桌面宽窗口（至少 900 像素）采用左右双栏，单局棋盘零纵跳并兼顾视口宽高双约束；右栏依次排布对局头、双方信息、翻步控制、**局势折线与恶手跳转条**、**置顶主阅读棋评区**与**可折叠定高着法表**（桌面 4 行，矮屏 3 行，收起后棋评区自动吸收空间）。手机端或窄于 900 像素的普通浏览窗口会自动切换为锁定顺序的纵向堆叠版式：**棋盘 → 翻步栏 → 定高当步棋评（国象评估条双行定高防裁切、步间零纵跳） → 局势折线与恶手跳转条 → 可折叠 4 行整行对齐着法滚动框 → 对局头与棋手信息**，无需横屏即可顺畅翻步读评（仅录制模式 `rec=1` 或显式传 `layout=compact` 时才隐藏信息栏、只保留棋盘与棋手条）。
- **局势折线、恶手快跳与评注区交互**：控制栏旁的进度/局势跳转条显示当前半回合进度，有分析时绘制先手视角静态 SVG 局势折线与大错（`??`）红点（无分析自动退化为细进度条），支持点击/拖动定位（聚焦滑块后亦可用方向键与 `Home`/`End` 在本盘内微调）及右侧 `◀ ?? ▶` 按钮在恶手间直跳。评注区分为固定顶栏（着法、标注/将军或将死徽章、仅当步有异常时亮显的微徽章、行棋方与定高引擎评估条）和独立滚动正文（首行直呈模型理由，连续通道重试 `⚠` 告警默认折叠在可展开摘要块内，用时与 token 等统计指标弱化沉底，溢出可滚时底部渐隐提示）；共享评分模块 `viewer/lib/eval.js` 将评分与胜率统一翻转为**先手（白方 / 红方）固定视角**，同步驱动双棋种左侧 `12px` 竖向 Eval Bar——国际象棋开局读取第 1 步真实 `wp_before` 按走子方翻转，中国象棋仅以红方厘兵/杀棋值经单调饱和函数驱动上黑下红高度并显示厘兵/杀棋读数（绝不伪造 `%` 胜率）；已完赛终局有分析时按 `Result` 覆盖评估条，侧栏在将死/绝杀终局步 `after="end …"` 隐藏引擎评分与胜率，仅非绝杀终局如子力不足、三次重复判和等保留引擎原始末步胜率供对照；对**未完对局（`Result "*"` 且含非空 `Termination`）**，末步在棋盘上展示暗场中性灰横幅（`#banner.unfinished`）并在 `#s-note` 呈现停盘原因，不点亮胜负也不计入比分，同时左侧 Eval Bar 保留真实非终局引擎评分；自动播放与录屏时，未完局停盘 `result` 帧保持 `resulthold` 停留但静音（`sound: null`），多盘全未完则停在最后一盘停盘横幅、不自动切入总比分页（显式传 `?summary=1` 渲染无比分的「未完探索记录」）；缺分析时自动隐藏条体。
- **双棋种统一广播暗场 2.5D 主题**：国际象棋与中国象棋均已定稿合入统一的护眼暗场调色（主文字上限 `#DCDCDC`）、实木棋盘、左侧 `12px` Eval Bar、轻量化暗玻终局横幅与去嵌套大字号总比分页（遗留 `?theme=classic` 书签自动优雅忽略，网页端与录屏态统一使用对外显示名）。国际象棋提供双原创纯矢量 2.5D Staunton 棋子皮肤（默认 `modern` 现代清晰、可选 `sculpted` 立体雕塑，非 `.compact` 网页端侧栏提供「现代 | 雕塑」二项切换）与首局 2.0s 3D 品牌开场；中国象棋采用本仓原创温润浅原木自然实木盘面（`xq-wood-board.webp`，基色 `#D2B992`，无拉丝感）、霞鹜文楷 TC v1.530（SIL OFL 1.1）36 字预烘焙居中 SVG 矢量轮廓（`xq-glyphs.js`，零 `<text>`、全平台零缺字且天然精确居中）、零 `<filter>` 三层接触影正宗传统双浅木 2.5D 车削立体圆子（浅象牙木红子朱砂红字红圈 / 浅蜜木黑子浓墨黑字黑圈）、高对比暖金走子锚点、朱砂将死亮环不压灰棋字、按实测卡片高度动态避让绝杀区的终局卡片及纯中象系列东方暗场总比分页（不触发西洋棋 3D 开场），同时在非 `.compact` 网页端侧栏提供「新版 | 旧版」（`?xqstyle=new|classic`，配 `localStorage` 记忆）实时对照切换。
- **手动翻步自动同步地址栏 `ply`**：手动按方向键、点击着法或点按翻步按钮后，浏览器地址栏会自动更新当前 `ply=`（及多盘时的 `game=`），直接复制当前网址即可把指定半回合局面分享给他人。
- **界面语言切换**：页面顶栏与空白首页提供中英切换入口，也可通过网址参数 `lang=en` / `lang=zh` 指定。阅读器只渲染记录中已有的理由与标注，不实时调用引擎，也不会凭空补齐棋谱未记录的指标。

常用网址参数可以用 `&` 接在 `files=...` 后：

| 参数示例 | 效果 |
| --- | --- |
| `autoplay=1&gap=1.5` | 自动播放，每个半回合 1.5 秒 |
| `anim=0` | 关闭走子滑动动画（默认 0.3 秒，已算在 gap 内） |
| `openhold=0.5` | 每盘开局停 0.5 秒再走第一步 |
| `game=1&ply=20` | 静态打开第一盘第 20 个半回合之后的局面（手动翻步也会自动更新 `ply`） |
| `ply=end` | 打开本盘终局 |
| `summary=1` | 多盘的总比分画面 |
| `layout=wide` / `layout=compact` | 强制双栏宽版 / 强制无右栏录屏窄版（未指定时 `>=900px` 双栏、`<900px` 手机纵向堆叠） |
| `sound=1&vol=0.5` | 打开音效并调轻；打开后先点页面或按键以允许浏览器发声 |
| `lang=en` | 英文界面；评注原文与象棋汉字棋子保留，象棋着法改显 WXF 记法 |
| `names=opus=Claude Opus,astra=GPT astra` | 覆盖显示名，比分仍按棋谱中的原名归属 |
| `title=1` | 每盘前加标题画面；默认不开 |
| `pieces=sculpted` | 切换国际象棋棋子皮肤：`modern`（默认现代清晰）或 `sculpted`（立体雕塑）；非 `.compact` 网页端侧栏带「现代 \| 雕塑」二项分段切换控件 |
| `xqstyle=classic` | 切换中国象棋盘面与棋子风格：`new`（默认 2.5D 自然实木与立体圆子）或 `classic`（纯 SVG 旧版盘子）；非 `.compact` 网页端侧栏带「新版 \| 旧版」实时切换并记忆于 `localStorage` |
| `eval=0` / `eval=1` | 控制双棋种左侧 Eval Bar：`.compact` 与桌面宽版默认开启；手机普通浏览窄屏（`≤ 520px`）默认隐藏不挤占棋盘，传 `eval=1` 可开启且 `390px` 宽下国象单格仍 `≥ 46px` |
| `intro=1` / `intro=0` | 控制国际象棋首局 2.0s 3D 品牌开场（`rec=1` 默认开启，普通浏览默认关闭，静止帧复用；中国象棋不触发） |

`game`、`ply`、`summary` 的静态定位不要和 `autoplay=1` 同用。网页默认静音；普通 PGN 的变着分支会跳过，仅播放主线。中国象棋棋谱须使用阅读器支持的 xqbase 记谱格式，不是任意文本棋谱。

## 准备录制工具

录制由 Node.js 脚本启动无头 Chromium 截图，再用 FFmpeg 拼成 MP4，不需要 Python 规则库，也不会调用模型。准备：

1. **Node.js >= 22** 与 npm（`node --test 'viewer/test/*.test.js'` 的引号通配需要 Node.js 22+；若使用 Node 18/20，可去掉单引号由 shell 展开：`node --test viewer/test/*.test.js`；截至 2026-12-31 测试套件共 146 项：80 项纯 JS 与棋谱回归 + 62 项浏览器/录屏测试 [其中 5 项另需 FFmpeg] + 4 项需 Python 规则库的往返测试，覆盖未完局展示、PGN 标签引号/反斜杠往返与全部 220 盘棋谱回归。2026-11-05 实测环境为 Node.js 24.20.0、npm 11.19.0）。
2. 在仓库根目录安装 `viewer/` 锁文件中的开发依赖：

   ```sh
   npm --prefix viewer ci
   ```

3. 可被 Playwright 驱动的 Chromium。`playwright-core` 不会在 `npm ci` 时自动下载浏览器；可通过 `--chromium /绝对路径/Chromium` 或设置 `VIEWER_CHROMIUM` 指定，未指定时脚本依次查找 Playwright 配套的缓存 Chromium（可在仓库根目录执行 `node viewer/node_modules/playwright-core/cli.js install --with-deps chromium` 安装与锁定版本 `1.58.2` 配套的浏览器）以及系统 `PATH` 和常见路径中的 `chromium`、`chromium-browser`、`google-chrome-stable`、`google-chrome`、`/snap/bin/chromium` 与 macOS `/Applications/Google Chrome.app/...`。
4. FFmpeg 可执行文件；用 `--ffmpeg /绝对路径/ffmpeg` 或 `VIEWER_FFMPEG` 指定，未指定时自动从 `PATH` 及常见系统路径（`/usr/bin/ffmpeg`、`/usr/local/bin/ffmpeg`、`/opt/homebrew/bin/ffmpeg`）查找。核对视频还需 `ffprobe`。
5. **Linux 服务器 / 无桌面环境的中文字体**：中国象棋棋盘全部 36 个汉字与路数已内嵌预烘焙居中矢量轮廓（`xq-glyphs.js`，零本机字体依赖、不会出现缺字方块）；但中文界面的棋手条、着法文字与终局横幅仍使用系统无衬线字体，在无桌面 Linux 环境录制中文界面视频或截图前请安装中文字体（如 Ubuntu/Debian：`sudo apt install fonts-noto-cjk`）。

页面自己不依赖这些开发工具。`viewer/package-lock.json` 固定了 `playwright-core` 版本；不必为浏览棋谱下载浏览器或安装视频工具。

## 录成 MP4

从仓库根目录运行，输出目录须已存在，使用尚未使用的文件名：

```sh
node viewer/record.mjs viewer/test/fixtures/chess-sample.pgn -o /tmp/chess-sample.mp4 --gap 1.5 --openhold 0.5
```

输出默认 3:4、1080×1440、H.264、30 fps，带走子和终局音效（未完局停盘 `result` 帧保持 `resulthold` 停留但静音）。多个输入按命令行顺序连播，最后加总比分（若输入全为未完局，则停在最后一盘停盘横幅、不切入总比分页；网页端显式传 `?summary=1` 才渲染无比分的「未完探索记录」）：

```sh
node viewer/record.mjs viewer/test/fixtures/chess-sample.pgn viewer/test/fixtures/xq-sample.pgn -o /tmp/two-samples.mp4 --gap 1.5 --openhold 0.5
```

给目录时自动读取其中的 `game.pgn`（例如直接录制单盘目录 `node viewer/record.mjs runs/g7-c-opus-astra-1 -o /tmp/g7-c-1.mp4 --gap 1.5 --openhold 0.5`，或多盘批次下的单盘子目录 `node viewer/record.mjs runs/zc/maia-1900-s1-w -o /tmp/zc-s1w.mp4`；多盘批次顶层如 `runs/zc` 只含 `summary.*`，须传具体单盘子目录），也支持仓库外的绝对路径。内建静态服务仅开放 `/rec/<i>/{game.pgn,analysis.jsonl}` 精确白名单（其中 `analysis.jsonl` 仅在同目录为非软链普通文件且通过预检匹配时以内存快照提供，目录其余文件不外露）。常用选项：`--no-sound` 无声、`--vol 0.5` 调轻、`--anim 0` 关动画、`--title` 加标题；`--resulthold` 调终局停留，`--summaryhold` 调多盘总比分停留；双棋种统一采用广播暗场主题与对外显示名（可选 `--pieces sculpted` 仅作用于国际象棋、`--no-eval` 关闭左侧评估条、`--no-intro` 跳过国象首局开场）。默认不加标题。`--aspect 9:16` 或 `16:9` 只改变视口，没有专门排版，使用前先检查画面。静态截图与 `.compact` 布局门禁核对可用 `node viewer/shot.mjs <输出目录> [--pieces modern|sculpted] [--no-eval] [--intro] --measure <名字>=<网址参数>`。完整录制选项：

```sh
node viewer/record.mjs --help
```

Ctrl-C 会关闭录制脚本自己的浏览器、服务和 FFmpeg，并清理本次中间产物；成功前输出写入同目录临时文件，成功后才改成目标文件名。

核对编码、尺寸与时长（`ffprobe` 需在 PATH，或写绝对路径）：

```sh
ffprobe -v error -select_streams v:0 -show_entries stream=codec_name,profile,pix_fmt,width,height,r_frame_rate:format=duration -of default=nw=1 /tmp/chess-sample.mp4
```

默认应为 H.264 High、yuv420p、1080×1440、30/1。再实际打开视频，检查开头、几步走子、中文和终局横幅（中国象棋盘面字形已预烘焙为居中矢量轮廓，跨平台外观一致）。

已入库的 107 个单盘目录 `runs/<tag>/game.pgn`（104 个正式完赛 + 3 个未完探索）与 7 个多盘批次子目录 `runs/<batch>/<game>/game.pgn` 已是最新导出的棋谱，可直接浏览或录制（无需也不可对其运行 `export`，因为体积庞大的底层 `game.jsonl` 未入库）。若录制自己新跑的模型对局，先确认对局已结束（本机 `game.jsonl` 最后一条为 `type=end`），再用 `python -m agi_chess export runs/<tag>` 导出或更新棋谱；若确需导出未完探索局，可显式传 `python -m agi_chess export --unfinished-reason "<公开停盘原因>" runs/<tag>`（写出 `Result "*"` 与停盘原因，不改 `game.jsonl`）。

英文录制在原命令后加 `--set lang=en --set "names=opus=Claude Opus,astra=GPT astra"`，也可同时用 `--openhold 0.5`。象棋英文着法为 WXF 显示，输入棋谱仍用 xqbase 格式。
