# 国际象棋与中国象棋转播级主题视觉资产溯源（MIT / CC0 1.0 / SIL OFL 1.1）

本目录收录 `viewer/` 国际象棋与中国象棋转播级视觉主题所需的全部静态视觉资产、预烘焙字形轮廓与可复现构建脚本。全部文件均严格遵循可信宽松/开源字形许可白名单（**本仓原创 MIT / 上游 MIT / CC0 1.0 Universal / SIL OFL 1.1（仅 `xq-glyphs.js` 单独适用，不影响宿主代码与其余素材许可）**），**不含任何 GPL / AGPL / LGPL / CC BY-NC-SA / 许可不明文件**。许可全文与声明见同目录 `LICENSE`。

---

## 资产来源与可复现说明

### 1. Modern 默认主皮肤：原创现代清晰 2.5D Staunton 棋子 Sprite（`pieces-modern.svg`）
- **许可**：MIT（本仓原创编写，无任何第三方图形或字体依赖）。
- **生成脚本**：`build_pieces_modern.py`（`python3 build_pieces_modern.py` 可 100% 确定性复现 `pieces-modern.svg`）。
- **规格与几何占格实测**：
  - 严格兼容 `cm-chessboard` `40×40` `viewBox` SVG Sprite 契约（顶层 `<g id="wk"> .. <g id="bp">` 共 12 枚），零 `<filter>`（静态烘焙多椭圆触地阴影，含阴影与黑子暗格微光环总包围盒 `x ∈ [4.50, 36.30]`、`y ∈ [2.05, 36.90]`，零溢出）。
  - 等比内缩对齐底座基线至 `y = 34.80`（与雕塑皮肤视觉等高，切换无跳动），彻底让开角落坐标；白象斜切口黑线收精 ~10% 更利落：
    - 统一底座基线：`y = 34.80`。
    - 大子（王/后/车/象/马）：主体 `minX ∈ [4.90, 5.65]`、`maxX ∈ [34.35, 35.10]`（宽度 `71.8%–75.5%`）、`minY ∈ [2.40, 3.75]`（高度 `77.6%–81.0%`，车顶缘 `y = 3.75`）。
    - 兵：主体 `x ∈ [8.45, 31.55]`（宽度 `57.8%`）、`y ∈ [6.60, 34.80]`（高度 `70.5%`）。

### 2. Sculpted 可选副皮肤：原创雕塑级 2.5D Staunton 棋子 Sprite（`pieces-staunton.svg`）
- **许可**：MIT（本仓原创编写，无任何第三方图形或字体依赖）。
- **生成脚本**：`build_pieces.py`（`python3 build_pieces.py` 可 100% 确定性复现 `pieces-staunton.svg`）。
- **规格与几何占格实测**：
  - 严格兼容 `cm-chessboard` `40×40` `viewBox` SVG Sprite 契约（顶层 `<g id="wk"> .. <g id="bp">` 共 12 枚），零 `<filter>`（静态烘焙 14 层椭圆触地阴影，含阴影总包围盒 `x ∈ [4.40, 38.40]`、`y ∈ [2.55, 37.55]`，零溢出）。
  - 整体等比向格心内缩 `5.2%`（`scale(0.948)`，`translate(1.04 1.36)`），彻底让开 `a8/a1` 左上角行标与底排右下角 `a–h` 列标：
    - 统一底座基线：`y = 34.80`（兵 `34.75`）。
    - 大子（王/后/车/象/马）：主体 `x ∈ [5.00, 35.00]`（宽度 `75.0%`）、`minY ∈ [2.55, 4.05]`（高度 `76.9%–80.6%`，车顶缘 `y = 4.05`）。
    - 兵：主体 `x ∈ [8.60, 31.40]`（宽度 `57.0%`）、`y ∈ [6.70, 34.75]`（高度 `70.1%`）。
  - 瓷白冷银白棋与枪灰黑钢+克制暖铜反光黑棋双体系。

### 3. 连续胡桃木棋盘纹理（`walnut-board.webp`）
- **上游资产**：Poly Haven — *European Walnut Veneer 04*（`european_walnut_veneer_04`，作者 Jenelle van Heerden）。
- **许可**：CC0 1.0 Universal（Public Domain，https://polyhaven.com/license）。
- **上游 URL**：
  - 资产页：https://polyhaven.com/a/european_walnut_veneer_04
  - 元数据 API：https://api.polyhaven.com/info/european_walnut_veneer_04
  - 原图下载：https://dl.polyhaven.org/file/ph-assets/Textures/png/2k/european_walnut_veneer_04/european_walnut_veneer_04_diff_2k.png
- **上游校验**：
  - 原始文件大小：`20,740,832` bytes
  - 上游公布 `files_hash`：`b277761fb3a5773f4b94be188eb03e14525d1e55`
  - 原始上游 MD5：`af089213b8f6717292500bd3a1f0a986`
  - 本地下载原图 SHA-256：`dece182ff15617c6764b7925eca45774b182b1bb886ff702ae0e14f3c86f558b`
- **派生加工**：
  - 整张 `1024×1024` 连续胡桃木纹经平场去漂移、亮度起伏校准至 `3.5%–4.1%`（`p95-p05`），烘焙为 8×8 浅格 `#C4AB89` / 深格 `#705343`（含极细 1px 拼花内缝与减半四角暗角），最终由 Pillow `quality=94, method=6` 编码为高画质 WebP（相对烘焙 PNG 实测 PSNR `45.13 dB`、RMSE `1.413`，无肉眼可察压缩噪点或块效应）。

### 4. 首局品牌开场 3D 暗场舞台底图（`stage-intro.webp`）
- **来源与许可**：MIT（本仓原创，基于 Gemini 图像生成 2K 棚拍 3D 图 `1752×2336` 经 Pillow `Image.Resampling.LANCZOS` 精准缩放至 `1080×1440` `3:4` 并以 `quality=93, method=6` 编码为高画质 WebP，无第三方贴图或外部受限素材依赖）。

### 5. 终局总比分页离线 3D 暗场舞台底图（`stage-summary.webp`）
- **上游 3D 几何网格**：`clarkerubber/Staunton-Pieces`（https://github.com/clarkerubber/Staunton-Pieces），**仅用于离线渲染 `stage-summary.webp`（`King.STL`）**（以及 `render_stage_3d.py` 可选参考开场）。
- **锁定 commit**：`cef2c79445380c5bffec461a80c7c91caf89b3b2`（2014-12-08 04:20:58 +1100）。
- **上游许可**：MIT（上游 `LICENSE` 文件 SHA-256：`9b704b1ddb3ffd8d9323fea402b71dbfd5649c26ecdeb3b84a5cc1a29326cb77`）。
- **审计范围**：仅引用纯 CAD 几何网格 `Source/Staunton/King/King.STL`（`948,284` bytes，SHA-256：`bd271ed9164d8b2cb1826cfd83a9fb1d4b06bed78caf9d1c0217d8d09c8e7ff5`），零外部贴图；显式排除 `Source/Readymake_Duchamp_Chess_Set`。
- **渲染环境与复现命令**：
  - 渲染器：Blender 5.2.2 LTS Cycles（Metal GPU，192 samples + Adaptive Sampling + OpenImageDenoise，AgX Base Contrast，16-bit PNG 暂存至系统临时目录，经确定性 TPDF 抖动量化后以 Pillow `quality=94, method=6` 导出 `1080×1440` 3:4 WebP）。
  - 复现脚本：`render_stage_3d.py`（MIT，本仓原创场景、灯光与材质；默认 `--only summary`，仅产出 `stage-summary.webp`，传 `--only intro|all` 时参考开场写入 `stage-intro-blender-ref.webp`，不覆盖正式 Gemini `stage-intro.webp`）。
  - 复现命令：
    ```bash
    blender --background --python viewer/vendor/broadcast-theme/render_stage_3d.py -- \
      --stl-dir /path/to/Staunton-Pieces/Source/Staunton --only summary --samples 192
    ```

### 6. 中国象棋原创自然实木棋盘纹理（`xq-wood-board.webp`）
- **来源与许可**：MIT（本仓原创程序化生成，无任何第三方贴图依赖，彻底消除平直木皮贴图的金属拉丝感）。
- **加工参数与可复现命令**：
  - 由 `scripts/build_xq_assets.py`（MIT 原创，仅依赖 Python 标准库与 Pillow，支持独立离线 100% 确定性复现）生成精确 `9 : 10.68`（`900×1068`）温润浅原木实木盘面（基色 `#D2B992`，RGB `210, 185, 146`）：采用离板心偏置大径切面舒缓弯曲年轮（带自然宽窄起伏与早晚材柔和过渡）、缓变心材温润色偏、局部漫反射木质纤维与 TPDF 确定性抖动，平均明度 `0.7351`，`p95-p05` 纹理起伏 `3.19%`，上下路数坐标带保持低暗角清亮（顶带 `0.7317` / 底带 `0.7361`），以 Pillow `quality=94, method=6` 导出 WebP。
  - 复现命令：
    ```bash
    python3 viewer/vendor/broadcast-theme/scripts/build_xq_assets.py --only wood
    ```

### 7. 中国象棋终局总比分页东方暗场底图（`xq-stage-summary.webp`）
- **来源与许可**：MIT（本仓原创程序化生成，无任何第三方贴图或西洋棋元素；同由 `scripts/build_xq_assets.py` 生成，支持 `--only summary` 离线 100% 确定性复现）。
- **规格**：`1080×1440`（`3:4`），对齐 `#101318` 暗场基底与 `post-studio` 反眩光护眼暗场标尺，含 TPDF 确定性抖动防 8-bit 暗部色带与底部克制透视棋盘台面线，以 Pillow `quality=93, method=6` 导出 WebP。

### 8. 中国象棋 36 字预烘焙居中 SVG 楷体矢量轮廓（`xq-glyphs.js`）
- **上游字体**：[霞鹜文楷 TC（LXGW WenKai TC）](https://github.com/lxgw/LxgwWenkaiTC) `v1.530` — `LXGWWenKaiTC-Medium.ttf`（基于 FONTWORKS 开源字体 [Klee One](https://github.com/fontworks-fonts/Klee) 衍生并采用传承/繁体楷体字形）。
- **官方下载 URL**：`https://github.com/lxgw/LxgwWenkaiTC/releases/download/v1.530/LXGWWenKaiTC-Medium.ttf`
- **许可**：**SIL Open Font License 1.1**（无 Reserved Font Name；仅 `xq-glyphs.js` 单独适用 SIL OFL 1.1，`xq-glyphs.js` 文件头保留双版权声明（`Copyright 2022-2026 The LXGW WenKai Project Authors` 与 `Copyright 2020 The Klee Project Authors`）与 SIL OFL 1.1 许可指针，完整 OFL 1.1 许可全文及双版权声明随附在同目录 `LICENSE`，符合 OFL 1.1 第 2 条要求，不影响宿主代码与其余素材的 MIT / CC0 许可）。提取脚本 `scripts/extract_xq_glyphs.py` 为本仓原创 MIT（且由 `build-pages.mjs` 过滤不打入 `_site/`）。
- **上游源 TTF 校验**：
  - 原始文件大小：`15,122,300` bytes
  - 源 TTF SHA-256：`649efd8516f42d36eacc05480d5dbd2713fb28fbd2bbee8ea76fc40875045c49`
- **36 字全清单与规格**：
  - 红方棋子 7 字：`帥仕相傌俥炮兵`
  - 黑方棋子 7 字：`將士象馬車砲卒`
  - 楚河汉界 4 字：`楚河漢界`
  - 红方路数 9 字：`九八七六五四三二一`
  - 黑方/英文全角路数 9 字：`１２３４５６７８９`
  - 坐标归一至 `XQ_GLYPH_EM = 100`（SVG y 轴向下），按精确二次贝塞尔极值包围盒把每字几何中心严格对齐至 `(0, 0)`；原始体积 `57,081` bytes（gzip `21,639` bytes），彻底消除全平台系统字体差异与离屏 Canvas 扫描依赖。
- **复现命令**（需 `fonttools`）：
  ```bash
  python3 viewer/vendor/broadcast-theme/scripts/extract_xq_glyphs.py \
    --font /path/to/LXGWWenKaiTC-Medium.ttf
  ```

---

## 入库文件校验清单

| 文件 | 许可 | 尺寸 / 说明 | 文件大小 | SHA-256 |
|---|---|---|---|---|
| `pieces-modern.svg` | MIT（原创） | 40×40 Modern 默认主皮肤 (`#wk..#bp`)，零 `<filter>` | 73,542 bytes (71.8 KB) | `5218b797824d318a31a83862f5c0164f5b13412385cb0312e50eee0b020ee2c5` |
| `pieces-staunton.svg` | MIT（原创） | 40×40 Sculpted 可选副皮肤 (`#wk..#bp`)，零 `<filter>` | 102,252 bytes (99.9 KB) | `2f3c012a595d974734074d2a8ee962d0d36651c09f6ffadba1a1a02e1312f1ae` |
| `walnut-board.webp` | CC0 1.0 派生 | 1024×1024 连续胡桃木 8×8 棋盘 | 104,804 bytes (102.3 KB) | `e1b20a0c8f3b94046f8b2fd429274648e6df0b320851b8b90d588d5d6f81e437` |
| `stage-intro.webp` | MIT（原创） | 1080×1440 (3:4) 首局品牌开场 3D 暗场底图（Gemini 棚拍） | 122,146 bytes (119.3 KB) | `3af3bf8e784464713e2916d560e43a91a27d406e25cf13cab909e914d39e0f28` |
| `stage-summary.webp` | MIT 派生 | 1080×1440 (3:4) 终局总比分页 3D 暗场底图（Blender Cycles） | 25,930 bytes (25.3 KB) | `fdf3ade20dcd1f61e3fa79c91c257ccb666de90dba9ece59ff13190ccfc7de1c` |
| `xq-wood-board.webp` | MIT（原创） | 900×1068 (9:10.68) 中国象棋原创温润浅原木棋盘（`#D2B992`） | 21,044 bytes (20.6 KB) | `92766d8d9673fe7bea18384a3bb07496ff685aaa014025f81747836a45bc59c8` |
| `xq-stage-summary.webp` | MIT（原创） | 1080×1440 (3:4) 中国象棋终局总比分页暗场底图 | 11,424 bytes (11.2 KB) | `22055c9f68c8a3770430bd7c461842c147b89e259da0e444999452510dc69014` |
| `xq-glyphs.js` | SIL OFL 1.1（衍生） | 霞鹜文楷 TC v1.530 Medium 36 字预烘焙居中 SVG `<path>` 轮廓（gzip 21.1 KiB） | 57,081 bytes (55.7 KB) | `c11420bd69dc0658b1c460e184d29d5ee49bbc3eced41532db38c52a4581c0a0` |
| `build_pieces_modern.py` | MIT（原创） | Modern 2.5D Staunton SVG 精灵图生成脚本 | 44,874 bytes (43.8 KB) | `26b4f5d7fa205232e502a50f93e13c31cb2e97c242d940150b6c075cad5d5140` |
| `build_pieces.py` | MIT（原创） | Sculpted 2.5D Staunton SVG 精灵图生成脚本 | 20,778 bytes (20.3 KB) | `52526dc5532afd914692d2b66bc3f65d1ec3242f99141172fc9af9d46b861d79` |
| `render_stage_3d.py` | MIT（原创） | Blender 5.2 Cycles 3D 舞台底图渲染脚本 | 33,885 bytes (33.1 KB) | `113514f49e44a8f4a40cfcf9faa0724f1608d52b43e40e8afb8836a89fdfcb4a` |
| `scripts/build_xq_assets.py` | MIT（原创） | 中国象棋自然实木盘面与暗场总比分底图可复现生成脚本 | 13,408 bytes (13.1 KB) | `31e7fc013490c726aa6fef46f8cbc0f18bd64d97fc74f88808622e4656c04571` |
| `scripts/extract_xq_glyphs.py` | MIT（原创） | 中国象棋 36 字居中 SVG `<path>` 确定性提取脚本 | 9,867 bytes (9.6 KB) | `4bb38866d7daec8369196f9a02e01079adc0d3b50d36c81d3f930334b9f88114` |

> 合规声明：经逐项核查，上述 13 项产物及全部上游依赖均属于本仓原创 MIT、上游 MIT、CC0 1.0 或 SIL OFL 1.1（仅 `xq-glyphs.js` 单独适用）许可，不存在任何 GPL、AGPL、LGPL 或 CC BY-NC-SA 传染性或非商用限制文件。
