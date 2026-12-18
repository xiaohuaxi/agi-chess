# 国际象棋转播级主题视觉资产溯源（MIT / CC0 1.0）

本目录收录 `viewer/` 国际象棋转播级视觉主题所需的全部静态视觉资产与可复现构建脚本。全部文件均严格遵循宽松许可白名单（**本仓原创 MIT / 上游 MIT / CC0 1.0 Universal**），**不含任何 GPL / AGPL / LGPL / CC BY-NC-SA / 许可不明文件**。许可全文与声明见同目录 `LICENSE`。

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

---

## 入库文件校验清单

| 文件 | 许可 | 尺寸 / 说明 | 文件大小 | SHA-256 |
|---|---|---|---|---|
| `pieces-modern.svg` | MIT（原创） | 40×40 Modern 默认主皮肤 (`#wk..#bp`)，零 `<filter>` | 73,542 bytes (71.8 KB) | `5218b797824d318a31a83862f5c0164f5b13412385cb0312e50eee0b020ee2c5` |
| `pieces-staunton.svg` | MIT（原创） | 40×40 Sculpted 可选副皮肤 (`#wk..#bp`)，零 `<filter>` | 102,252 bytes (99.9 KB) | `2f3c012a595d974734074d2a8ee962d0d36651c09f6ffadba1a1a02e1312f1ae` |
| `walnut-board.webp` | CC0 1.0 派生 | 1024×1024 连续胡桃木 8×8 棋盘 | 104,804 bytes (102.3 KB) | `e1b20a0c8f3b94046f8b2fd429274648e6df0b320851b8b90d588d5d6f81e437` |
| `stage-intro.webp` | MIT（原创） | 1080×1440 (3:4) 首局品牌开场 3D 暗场底图（Gemini 棚拍） | 122,146 bytes (119.3 KB) | `3af3bf8e784464713e2916d560e43a91a27d406e25cf13cab909e914d39e0f28` |
| `stage-summary.webp` | MIT 派生 | 1080×1440 (3:4) 终局总比分页 3D 暗场底图（Blender Cycles） | 25,930 bytes (25.3 KB) | `fdf3ade20dcd1f61e3fa79c91c257ccb666de90dba9ece59ff13190ccfc7de1c` |
| `build_pieces_modern.py` | MIT（原创） | Modern 2.5D Staunton SVG 精灵图生成脚本 | 44,874 bytes (43.8 KB) | `26b4f5d7fa205232e502a50f93e13c31cb2e97c242d940150b6c075cad5d5140` |
| `build_pieces.py` | MIT（原创） | Sculpted 2.5D Staunton SVG 精灵图生成脚本 | 20,778 bytes (20.3 KB) | `52526dc5532afd914692d2b66bc3f65d1ec3242f99141172fc9af9d46b861d79` |
| `render_stage_3d.py` | MIT（原创） | Blender 5.2 Cycles 3D 舞台底图渲染脚本 | 33,885 bytes (33.1 KB) | `113514f49e44a8f4a40cfcf9faa0724f1608d52b43e40e8afb8836a89fdfcb4a` |

> 合规声明：经逐项核查，上述 8 项产物及全部上游依赖均属于本仓原创 MIT、上游 MIT 或 CC0 1.0 许可，不存在任何 GPL、AGPL、LGPL 或 CC BY-NC-SA 传染性或非商用限制文件。
