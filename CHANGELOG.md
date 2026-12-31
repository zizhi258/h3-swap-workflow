# Changelog

记录本工作流在 RTX 5070 Ti 16GB 真机实战中每一代核心突破与量化对照数据。

## v2.4.0 — 2026-12-31（攻克 90° 横躺仰卧死角：视频旋正 `736×1312` 换脸再旋回）
- **根因证伪与定位**：在全片最难的 60°–90° 横躺仰卧镜头（原未旋转 `af = 0.048, src = 0.708` 彻底穿透原脸）上做了控制变量双路线对照：
  - 仅旋转 `<Picture 1>` 参考图 `+55°`（Method B）：`af = 0.013, src = 0.865` → **彻底证伪**，说明瓶颈在于 MiniMax-H3 视频 DiT 内部仅对**正立视频人脸**具备强先验；
  - 将横屏 `1312×736` 引导视频通过 FFmpeg `transpose=1` 无损旋正为等像素 `736×1312` 竖屏、配合竖屏方位提示词以 `--size 736x1312` 渲染，出片后 `transpose=2` 旋回 `1312×736`（Method A）：**`af` 从 `0.048` 暴涨 `7.4×` 至 `0.371`（闭眼高分）**，`delta` 反转 `+0.50`，连原片白丝也彻底消除为干净裸腿。
- **流水线升级**：`pipelines/run_v23_highlights.py` 原生支持在 `{cid}_meta.json` 配置 `"rotate_mode": "cw90" | "ccw90"`，自动完成前置旋正引导切片、`736×1312` 无损 `--extend:5` 链式渲染、正立态双看门狗与 `tela decode`、以及出片无损反向旋回 `1312×736`。

## v2.3.0 — 2026-12-31（活表情不木头人 + 一体化仓库整合）
- **核心发现（同人种活表情死结破局）**：在东亚换东亚（同人种同齐刘海）的宽/中景高潮段落中，发现两难现象：
  - `guide:0.40mp` + 淡定模板词（`large dark brown eyes` + `relaxed lip corners`）→ 像度高（`0.643`）但全程瞪眼木头人（`MAR corr = 0.165`）；
  - `guide:0.40mp` + 闭眼皱眉高潮词 → 表情 1:1 活过来（`MAR corr = 0.74–0.88`），但 DiT 偷懒抄袭原演员人脸（`s_source = 0.689`, `s_target = 0.144`）。
- **v2.3 黄金配方**：
  1. 提示词彻底删去强迫睁眼的 `large dark brown eyes` 与死板模板 `relaxed lip corners`，对照 `640×360` 高清接触表**逐窗如实写出原片闭眼、皱眉、仰头、羞笑、喘息情绪**；
  2. 同人种活表情段将引导视频分辨率精准压至 **`guide:0.30mp`**（高于面瘫底线 `0.23mp`，同时切断原演员细五官抄袭）配 `char_face:0.92mp`。
  3. 实测闭眼高潮地狱测试段：`s_target = 0.481`（闭眼大仰角高分）、`s_source = 0.141`（零串脸）、`delta = +0.340`、`flow = 0.551`，整段复验 `ArcFace = 0.606` 且 1:1 还原闭眼耸肩高潮神态。
- **工程化整合**：收编 3 大 Skill（`minimax-h3-tela-swap`、`h3-ref-asset-prompts`、`dsh-operations`）、参数化 `pipelines/`（NVDEC 全片高光扫描 / 5 帧重叠切片 / v2.3 无损短链流水线）与双向 Skill 同步脚本。

## v2.2.0 — 2026-12-30（`tela v0.6.2` 无损潜空间 `--extend:5` + 6 步 LoRA 短链边界）
- **消灭段间重影闪烁**：升级 `sfumato-ai/tela` 至 `v0.6.2 (cu134)`，以 `--decode=off` + `--extend prev.safetensors:5:no-audio` + `tela decode :overlap=5` 替代像素空间 6 帧 Alpha 叠化；实测段间接缝 7 帧跳变从 `+53.38` 暴降至 **`-1.19`**。
- **根治宽景滚雪球放大漂移**：在 `validate_h3_prompts.py --wide-shot` 新增拦截虚构 `push-in / zoom in / dolly in / tight close-up` 硬校验，景别误差 `zoom_err_max` 从 `0.57` 降至 `0.026–0.082`。
- **摸清 6 步蒸馏 LoRA 噪点雪崩边界**：实测连续 `--extend` ≥6 段叠加 `--prefix-noise-aug 0.08` 及 `pores` 词会在腿部爆发高频黑斑与暗部雪花；定稿 **单链硬上限 `≤ 4 段`（30–45s）**、**默认不传 `--prefix-noise-aug`**、删 `pores` 改 `smooth natural matte human skin`，超长片采用「精华高光短链 + 0.35s 黑场过渡」。
- **新增 Phase 0.5 超长视频精华片段模式**：NVDEC + GPU 2 分钟全片扫脸/清晰度/切镜生成 `640×360` Top-K 候选图。

## v2.1.0 — 2026-12-29（去伪人自然口型 + 景别分层）
- **根治跨骨相硅胶大嘴伪人感**：全片禁用 `wide open / gaping / tongue out / tongue showing / jaw dropped`，`validate_h3_prompts.py` 内置 `RE_UNCANNY_MOUTH` 拦截。
- **景别分层**：宽景段禁止塞入 `upper teeth / nasolabial / cheek tension / mouth interior` 近景微解剖词，避免抢占 DiT 注意力导致身体构图偏移。
- 全 25 段（4 分 39 秒）同口径实测：ArcFace 均值 `+0.0234`、`<0.38` 低分帧减少 `30%`、嘴部动态比 `std_ratio` 从夸张 `0.987` 回归自然 `0.869`。

## v2.0.0 — 2026-12-28（RTX 5070 Ti 16GB 六阶段 SOP 与参考图自动化）
- 确立 `h3-ref-asset-prompts`（Krea2 QuadView + ComfyUI 自动抽帧出图 + C2 胸部写实精修 + 最小通道 RGB 白带精裁 + 去残影紧凑横拼）与 `minimax-h3-tela-swap` 分工架构。
- 确立分段挂图矩阵（`:0.92mp` 防隐式降档、`:0.65mp:prompt` 防盖裆与红染、0 人脸段主脸 `:prompt` 防凭空塞脸）。
- 建立 GPU 三合一客观质检（ArcFace + 抗换装 Motion/Framing + 106 点 MAR）与精确帧切片 `--facefix` 6 帧余弦羽化回填。
