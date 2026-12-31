---
name: h3-ref-asset-prompts
description: 根据视频或人物/服装照片，自动抽帧选最佳参考帧、由 DSH 编写 Krea2 QuadView 提示词并直接操控本机 ComfyUI (127.0.0.1:8188) 全自动生成人物资产（正常版/色色版）与遮脸人台服装资产（正常版/色色版），附自动裁切与横拼脚本。用于为 MiniMax-H3 (tela) 视频换脸与换装一键生产高质量参考图资产。
---

# H3 人物/服装参考图资产全自动生成（Krea2 QuadView + 本地 ComfyUI）

本 Skill 专职**从视频或单张图片端到端生产 MiniMax-H3 参考图资产**（支持「仅给提示词」与「自动抽帧 + 操控本机 ComfyUI 直接出图 + 复检裁切交付」双模式；视频换脸渲染见 `minimax-h3-tela-swap`）。完整英文可复制模板、变体句与失败处置表见 [references/templates.md](references/templates.md)。

---

## 1. 四大标准资产类型（按用户需求精准路由）

| 资产大类 | 版本 | 默认产出内容 | 使用的模板 & ComfyUI 跑法 |
|---|---|---|---|
| **人物资产** | **正常版**（保留原服装） | **实测最高像度路线**：跑原生 `1536×1024`（`QuadView LoRA=1.0`）三视图后 **自动只裁出左 40% 正脸特写 `face_closeup.png`（`1024×1024`）**，**不导出**未遮脸的 `front.png`/`side.png`（实测左 40% ArcFace 像度高达 `0.92+`，远高于强跑 `1024×1536` 单张的 `0.75` 与关 LoRA 的 `0.63`） | [templates.md §1 保留原服装版](references/templates.md#保留原服装版)（仅当明确需要竖版半身单图时用 [§2](references/templates.md#正脸保留原服装版)） |
| **人物资产** | **色色版**（裸体无毛） | **实测最高像度路线**：先将参考帧裁至「头部+发型+头饰」区物理隔绝衣袜串入 → 跑原生 `1536×1024`（`QuadView LoRA=1.0`）裸体三视图 → **自动只裁出左 40% 裸体正脸特写 `face_closeup.png`（`1024×1024`）**，**不导出**未遮脸的 `front.png`/`side.png` | [templates.md §1 裸体版](references/templates.md#裸体版)（仅当明确需要竖版裸胸单图时用 [§2](references/templates.md#正脸裸体版)） |
| **服装资产**（遮脸白人台） | **正常版**（正常服饰） | `1536×1024` 遮脸白人台正常服饰两视图（正+侧）或三视图（正+背+侧），保留发型与头饰、无真人五官 | [templates.md §3 模板 1/2](references/templates.md#模板-1正常服饰版--两视图正面侧面) · `1536×1024` |
| **服装资产**（遮脸白人台） | **色色版**（半脱态） | **推荐稳态方案**：拆跑「正面单张（`1024×1536`）+ 背面单张（`1024×1536`）」后用 `stitch-h` **自动剔除边缘白模残影 + 紧裁白边紧凑横拼（默认 `~860×1024`，`gap=16`，Tela `0.45mp/0.92mp` 有效主体高度直接 +28%）**；亦支持两视图直出 | [templates.md §3 模板 5+6](references/templates.md#模板-5色色版--正面单张推荐防多画人)（两视图见 [模板 3](references/templates.md#模板-3色色半脱版--两视图正面侧面)） |

---

## 2. 本机 ComfyUI 固定工作流与内置资产

- **API 模板**：
  - 主生成：`workflows/krea2_quadview_api.json`（由用户原版 `workflows/krea2_quadview_ui.json` 无损转换）
  - 胸部去塑料写实精修（C2 配方）：`workflows/krea2_chest_refine_api.json`（`FinePorn_V7` + `Krea2_AsianAdultNSFW_r29:0.80` + `Verite_realism:0.50` + `seedra_skin_krea2:0.45` + `DifferentialDiffusion`，`12 steps / cfg=1 / denoise=0.55`）
- **本机地址**：`http://127.0.0.1:8188`（启动器：`C:\project\ComfyUI-aki-v3.2\绘世启动器.exe`）
- **固定模型栈**：
  - 主生成底模（节点 25）：`Krea2\Krea2-Kroma-IntoRealismKrea2V6_int8_convrot-★★★真实高清.safetensors`
  - 胸部精修底模：`Krea2\Krea2-Kroma-fineporn_V7_int8-★★★真实高清.safetensors`
  - LoRA：主生成 `Krea2-四视图QuadView_krea2_v1.safetensors`（`1.0`）；胸部精修 `Krea2_AsianAdultNSFW_r29.safetensors`（`0.80`）+ `Verite_realism.safetensors`（`0.50`）+ `seedra_skin_krea2.safetensors`（`0.45`，触发词 `r3alsk1n`）
  - CLIP（节点 21）：`qwen3vl_4b_fp8_scaled.safetensors`（`type=krea2`）
  - VAE（节点 9）：`qwen_image_vae.safetensors`
- **关键节点**：参考图进 **节点 17（`LoadImage`）**；英文正向提示词进 **节点 24（`Krea2EditGroundedEncode`）**；**节点 22 negative 留空**（`cfg=1.0` 下负向无效）；画幅在 **节点 7（`EmptySD3LatentImage`）**；采样默认 `10 steps / cfg=1 / euler / simple / denoise=1`。
- **内置脚本**（均兼容 Windows 中文路径）：
  - `scripts/select_best_frames.py`：视频智能抽帧打分（默认 CPU 运行 `buffalo_l`，**0 MB 显存占用**不与 ComfyUI 抢显存），输出全分辨率 Top-K 候选 PNG + `640×360/格` 高清 1280px 选帧图；
  - `scripts/run_comfyui_krea2.py`：本机 ComfyUI 体检（`check`）、自动上传并出图（`generate`）、**无损胸部去塑料写实精修（`refine-chest`，C2 配方 11 秒极速局部重修，人脸/发型/服装 100% 像素不动）**、最小通道 RGB 白带精裁与 4 栏/离群宽度告警（`crop-3view`，支持 `--manual-cuts` 兜底）、自动剔除边缘白模残影的紧凑横拼（`stitch-h`，默认 `height=1024` + `gap=16` 吃满 Tela 面积预算）与释放显存（`free-vram`）。

---

## 3. 全自动生产流水线（输入视频或图片 → 自动交付成品资产）

> **主调度分工**：主 Agent 负责抽帧、脚本执行、ComfyUI API 操控与后处理交付；**所有识图选帧、服化道细项描写、英文 Krea2 提示词编写与成图视觉验收全部经 `dsh-supervisor.mjs`（`--max-steps 50`）派发给 DSH 完成**。

### Step 0｜环境与显存互斥检查
先确认本机 ComfyUI 在线、4 个权重完整且 `tela.exe` 未占用 GPU：
```powershell
& 'C:\project\minimax-h3-tela-swap\.venv\Scripts\python.exe' `
  '%USERPROFILE%\.gemini\config\skills\h3-ref-asset-prompts\scripts\run_comfyui_krea2.py' check
```
- 若返回 `COMFYUI_UNREACHABLE`，明确提示用户先启动 `绘世启动器.exe` 确认 `127.0.0.1:8188` 就绪后再继续（**严禁在 `tela.exe` 渲染中强行启动 ComfyUI**）。

### Step 1｜视频自动抽帧与客观初筛（输入为图片时跳过）
根据需求传 `--mode character`、`--mode outfit` 或 `--mode both`（默认 `--top-k 4` 生成 `2×2` `1280×720` 高清候选图，每格精确 `640×360`，`--device cpu` 零显存冲突）：
```powershell
& 'C:\project\minimax-h3-tela-swap\.venv\Scripts\python.exe' `
  '%USERPROFILE%\.gemini\config\skills\h3-ref-asset-prompts\scripts\select_best_frames.py' `
  --video '<视频绝对路径>' `
  --out-dir '<工作目录>\frames' `
  --mode both `
  --top-k 4 `
  --device cpu
```
产出：
- `character_candidates_hd.jpg` + `character_top1..4.png`（综合正脸置信度、`yaw/pitch/roll` 正面度、脸部锐度、头顶发饰余量与曝光）
- `outfit_candidates_hd.jpg` + `outfit_top1..4.png`（综合躯干/全身锐度、非大头特写的全身/大半身构图、时间与视角多样性）
- `selection_report.json`

### Step 2｜DSH 高清选帧 + 一次性编写对应版本英文提示词（强制 `high`，合并单次短会话省额度）
通过 `dsh-supervisor.mjs`（保持默认 `high`，不挂 `effort-low`，`--max-steps 50`）把 `<工作目录>\frames\character_candidates_hd.jpg` 和/或 `outfit_candidates_hd.jpg`（每次喂图 ≤ 2 张、宽 1280px）连同 `references/templates.md` 路径交给 DSH，**一次会话内同步完成**：
1. 从 `C1–C4` / `O1–O4` 中**视觉精选最清晰、无遮挡、表情自然、发型/服装完整的那 1 帧**（分别记录最佳人物帧与最佳服装帧，严禁脑补未出现的衣物或回避描述）；
2. 严格按 [references/templates.md](references/templates.md) 逐项填写 `[FACE]`、`[HAIR & HEAD ORNAMENTS]`、`[OUTFIT]`，将所需版本的完整英文正向提示词分别落盘为纯 UTF-8 `.txt` 文件（例如 `char_normal.txt`、`char_nsfw.txt`、`outfit_normal.txt`、`outfit_nsfw_front.txt`、`outfit_nsfw_back.txt`），并写一份 `plan.json` 标注每份提示词对应的参考帧路径与目标画幅。

### Step 3｜操控本机 ComfyUI 自动出图
逐项调用 `run_comfyui_krea2.py generate`（自动处理中文路径、上传参考图、注入节点 24、轮询等待并下载保存为 PNG）：
```powershell
# 示例 1：三视图 / 两视图（默认 1536x1024）
& 'C:\project\minimax-h3-tela-swap\.venv\Scripts\python.exe' `
  '%USERPROFILE%\.gemini\config\skills\h3-ref-asset-prompts\scripts\run_comfyui_krea2.py' generate `
  --image '<选定的高清参考帧.png>' `
  --prompt-file '<工作目录>\prompts\char_normal.txt' `
  --out '<交付目录>\人物资产_正常版_三视图.png' `
  --width 1536 --height 1024 --save-meta

# 示例 2：服装色色版拆正面单张 + 背面单张（1024x1536 竖版更稳，防多画人）
& 'C:\project\minimax-h3-tela-swap\.venv\Scripts\python.exe' `
  '%USERPROFILE%\.gemini\config\skills\h3-ref-asset-prompts\scripts\run_comfyui_krea2.py' generate `
  --image '<选定的服装参考帧.png>' `
  --prompt-file '<工作目录>\prompts\outfit_nsfw_front.txt' `
  --out '<工作目录>\renders\outfit_nsfw_front.png' `
  --width 1024 --height 1536 --save-meta
```

### Step 4｜DSH 视觉验收与自动重试门禁
将 ComfyUI 产出的成品 PNG 交给 DSH 视觉验收（**人物正常版/服装正常版**允许挂 `effort-low.patch.yml`；**人物色色版/服装色色版及遮脸人台侧面防露脸检查**强制保持 `high`）：
- **人物资产验收项**：人脸与原参考帧高度一致、发型与头饰一致、三视图人数严格为 3（无多画/缺腿）；色色版须确认完全无衣物残留且阴部干净无毛。
- **服装资产验收项**：服装款式/颜色/袜鞋/头饰忠实原视频、人数与视角严格正确、**所有人台头部（含侧面）完全为光滑空白白色无五官轮廓**；色色版须确认露胸、无内裤、露阴部/背面露臀缝符合预期。
- **不达标处置**：若出现多画人、侧面露五官、内裤/衣物残留或脸偏，按 [templates.md 失败处置表](references/templates.md#常见失败--处置表) 换新 `--seed` 或微调提示词自动重跑（单张最多重试 2 次；若色色两视图/三视图反复多画人，自动切换为「正面单张 + 背面单张」再横拼）。

### Step 4.5｜色色版资产胸部去塑料写实精修（必做，C2 极速 11s 无损重修）
`IntoRealismKrea2V6 + QuadView LoRA=1.0` 易将裸胸渲染成发亮硅胶/塑料球质感。对通过视觉验收的**服装色色版正面单张**（在 `stitch-h` 之前）以及**人物色色版三视图**（如需保留全身存档），统一跑一遍 `refine-chest`（C2 配方：`FinePorn_V7 + Krea2_AsianAdultNSFW_r29:0.80 + Verite_realism:0.50 + seedra_skin_krea2:0.45 + DifferentialDiffusion, denoise=0.55`），自动裁切放大至 `1024×1024` 局部重修并羽化回贴，**人脸、发型与服装 100% 像素级不变，胸型挺拔不下垂、彻底消除塑料高光**：
```powershell
# 1) 服装色色版正面单张（在 stitch-h 之前执行，约 11 秒）
& 'C:\project\minimax-h3-tela-swap\.venv\Scripts\python.exe' `
  '%USERPROFILE%\.gemini\config\skills\h3-ref-asset-prompts\scripts\run_comfyui_krea2.py' refine-chest `
  --input '<工作目录>\renders\outfit_nsfw_front.png' `
  --out '<工作目录>\renders\outfit_nsfw_front.png' `
  --mode single-front --denoise 0.55

# 2) 人物色色版三视图（自动精修中间正面与右侧面，左侧大特写 100% 不动）
& 'C:\project\minimax-h3-tela-swap\.venv\Scripts\python.exe' `
  '%USERPROFILE%\.gemini\config\skills\h3-ref-asset-prompts\scripts\run_comfyui_krea2.py' refine-chest `
  --input '<交付目录>\人物资产_色色版_三视图.png' `
  --out '<交付目录>\人物资产_色色版_三视图.png' `
  --mode 3view-nude --include-side --denoise 0.55
```

### Step 5｜自动裁切 / 紧凑横拼交付与释放显存
1. **人物三视图提取正脸特写**（内置 `TelaContactSheet` 同款最小通道 RGB 白带检测，自动兼容 3 栏与偶发 4 栏并附宽度离群告警；默认**只输出 `1024×1024` `face_closeup.png`** 供 Tela `:0.92mp`，**不导出未遮脸的 `front.png`/`side.png`**；若白带异常可传 `--manual-cuts "540,862,1188"` 手动指定原图像素切线）：
```powershell
& 'C:\project\minimax-h3-tela-swap\.venv\Scripts\python.exe' `
  '%USERPROFILE%\.gemini\config\skills\h3-ref-asset-prompts\scripts\run_comfyui_krea2.py' crop-3view `
  --input '<交付目录>\人物资产_色色版_三视图.png' `
  --out-dir '<交付目录>'
```
2. **服装色色版正/背面单张自动去残影 + 紧凑横拼**（默认自动按非白连通域丢弃边缘多余白模残影，并紧裁两侧大白边按 `height=1024 / gap=16` 紧凑拼出约 `~860×1024` 成品，Tela `:0.45mp / :0.92mp` 有效高度较 `1536×1024` 大白边版提升 **+28%**；如需固定 `1536×1024` 画布可加 `--fixed-canvas --width 1536`）：
```powershell
& 'C:\project\minimax-h3-tela-swap\.venv\Scripts\python.exe' `
  '%USERPROFILE%\.gemini\config\skills\h3-ref-asset-prompts\scripts\run_comfyui_krea2.py' stitch-h `
  --inputs '<工作目录>\renders\outfit_nsfw_front.png' '<工作目录>\renders\outfit_nsfw_back.png' `
  --out '<交付目录>\服装资产_色色版_正背拼接.png' `
  --height 1024 --gap 16
```
3. **收尾释放显存**（若紧接着要跑 `tela.exe` 换脸，务必释放 ComfyUI 显存）：
```powershell
& 'C:\project\minimax-h3-tela-swap\.venv\Scripts\python.exe' `
  '%USERPROFILE%\.gemini\config\skills\h3-ref-asset-prompts\scripts\run_comfyui_krea2.py' free-vram
```

---

## 4. 仅需输出提示词时的快速路由（兼容纯手工 ComfyUI）

如果用户**只想要可复制英文提示词**（不跑本机 ComfyUI）：
- 按需求直接输出对应版本的纯英文代码块（逐项填实 `[FACE]`、`[HAIR & HEAD ORNAMENTS]`、`[OUTFIT]`，不套用旧角色）；
- 末尾附一句提示：`粘进节点 24，节点 22 留空，1536×1024 横板（单张正/背面可改 1024×1536）`。

---

## 5. 核心铁律（防翻车 Checklist）

1. **裸体版三视图**：`no clothing at all` 后必须逐项列明 `no top, no bra, no shirt, no skirt, no underwear, no stockings, no fabric, nothing covering or wrapping the body`；默认附阴部无毛句 `Her pubic area is completely hairless and smooth: a bare, freshly shaved vulva with no pubic hair and no stubble, the whole pubic region clean and clearly visible.`（正脸特写只到锁骨/胸口，不写阴部句）。
2. **遮脸人台服装资产**：
   - 写死人数与站位（`exactly TWO/THREE full-body figures ...`）；
   - **侧面必须追加防露脸句**：`seen from the side with NO nose, NO lips, NO chin, NO eye, NO eyebrow, NO eyelashes and NO facial contour protruding from it`；
   - 发型与头饰留在人台头上（`on the mannequin head`）；
   - 色色半脱态首选 **正面单张 + 背面单张（`single figure only`）** 分别跑完再 `stitch-h` 横拼。
3. **GPU 单卡互斥红线**：
   - `select_best_frames.py` 默认走 `--device cpu`（0 MB VRAM），可与已打开的 ComfyUI 安全共存；
   - `run_comfyui_krea2.py generate` 内置检测 `tela.exe` 互斥保护；全部出图结束后执行 `free-vram` 再切回 `tela.exe` 渲染。
4. **与 H3 视频换脸配合原则（去全身小脸污染 + 防串衣袜）**：
   - **身份参考只喂高精正脸大特写**（单张正脸大特写或三视图裁出的 `face_closeup.png:0.92mp`）；**禁止把未遮脸的全身 `front.png` / `side.png` 喂给 Tela**（全身小图人脸精度低，会直接拉低换脸像度；若极少数场景必须借全身比例参考，也必须先遮脸）；
   - **从穿衣视频帧生成「人物色色版（裸体）」时**，先将人物参考帧裁切至「头部 + 发型 + 头饰」区域再送进 ComfyUI，可物理隔绝下半身衣物/袜子串入裸体图，同时放大参考人脸提升像度；
   - 视频里需要露胸/露下体时，必须使用**色色半脱态遮脸人台服装资产**，并在 `minimax-h3-tela-swap` 中按场景配合 `:0.45mp` 或 `:0.65mp:prompt`。
