# Changelog

记录本工作流在 RTX 5070 Ti 16GB 真机实战中每一代核心突破与架构演进。

## v3.0.0 — 2027-01-01（First-Pass-Right 工程化重构）
- **新增 `preflight_router.py`（自动预检与风险路由）**：
  - 逐帧 160×90 计算 HSV 直方图 Bhattacharyya 距离与像素 MAD，合并 8 帧内峰值区分 `high` / `candidate` 切点，自动判定 `join_prev`（`none / extend5 / hard`）与段内 `mid_cuts`；
  - 基于双眼连线自动测算人脸倾角，在检出率 <75% 或 P75 倾角 ≥45° 时自动评估 `cw90`（`transpose=1`）/ `ccw90`（`transpose=2`），优于原方向 0.04 即切换整片渲染方向并输出对应方向高清接触表；
  - 自动统计人脸面积、EAR 闭眼代理（`<0.19`）、106 点 MAR 与 `same_ethnicity_risk`（源/目标嵌入相似度 ≥0.30），按优先级自动分流 6 大风险类（`high_risk_skip / headless / rotated_lying / high_motion_or_cut / live_expr_closed_eyes / standard`）与引导视频初值（`0.40mp / 0.30mp / 0.36mp`）。
- **新增 `compile_prompts.py` + `scene_spec.json` 契约 + 升级 `validate_h3_prompts.py`**：
  - DSH 不再手工拼接 2,400 字符模板，只需按接触表填写结构化视觉观察 JSON（`character_profile` 单次建档 + 每窗事实字段）；
  - 编译器确定性输出 UTF-8 无 BOM 六段式提示词（`2050–2480` 字符）与 `<cid>_sN_meta.json`，强制正文 `<Picture 1>` 锚点、`:prompt` 服装 `outfit_core` 逐项复现（`--require-kw`），默认禁用毛孔词、静态表情套话、否定词与伪人大嘴词，严禁正则补丁。
- **新增 `run_pipeline.py`（探针 + 熔断 + 断点续跑全自动编排器）**：
  - 支持 `--dry-run` 预演、`--mode probe`（`step2` 两步极速预览或 `full73` 完整 6 步单窗；默认按风险类抽样，支持 `--probe-all-clips` 每片单测）；
  - 集成 Tela `refmod` 单人角色烘焙（`--use-refmod`）对抗顽固身份泄漏；
  - 严格熔断：`blocked_probe` / `aborted_at_s1` 立即止损，每段最多针对性重试 1 次，单链上限 4 段禁用前缀噪声增强，同组潜文件 `tela decode --crf 0` 统一解码，Pass 2 `--facefix`（最多 2 处、多脸排重、羽化后增益 `>= +0.05` 才回填），正立空间完成三合一体检与 `ex7_peak` 接缝审计后再旋回 CRF 16 成片，原子写入 `pipeline_report.json`。

## v2.4.0 — 2026-12-31（攻克 90° 横躺仰卧死角：视频旋正 `736×1312` 换脸再旋回）
- 实测证伪仅旋转参考图（`af = 0.013`），证实瓶颈在视频 DiT 对正立视频人脸的先验；横屏 `1312×736` 经 `transpose=1` 旋正为 `736×1312` 渲染后再 `transpose=2` 旋回，成功救活 `C18`（`af 0.14 → 0.702`, `MAR = 0.937`）与 `C19`（`flow = 0.344`）。

## v2.3.0 — 2026-12-31（同人种活表情不木头人配方）
- 删去 `large dark brown eyes` 与 `relaxed lip corners`，逐窗实写闭眼/皱眉/仰头情绪并配合 `guide:0.30mp` + 正文 `<Picture 1>` 强锚点，兼得纯正目标脸与 100% 活表情。

## v2.2.0 — 2026-12-30（`tela v0.6.2` 无损潜空间 `--extend:5` + 6 步 LoRA 短链边界）
- 以 `--decode=off` + `--extend:5:no-audio` + `tela decode :overlap=5` 消灭像素叠化重影闪烁（接缝跳变 `+53.38 → -1.19`）；摸清 6 步蒸馏 LoRA 噪点黑斑边界，确立单链 `≤ 4` 段且禁用 `--prefix-noise-aug` 与 `pores` 词。

## v2.1.0 — 2026-12-29（去伪人自然口型 + 景别分层）
- 全片禁用夸张大嘴/吐舌词，宽景段禁写近景微解剖词与虚构 `push-in`，根治硅胶 O 型嘴与宽景放大漂移。

## v2.0.0 — 2026-12-28（RTX 5070 Ti 16GB 六阶段 SOP 与参考图自动化）
- 确立 `h3-ref-asset-prompts`（Krea2 QuadView + ComfyUI 自动抽帧/C2 胸部精修/白带精裁/紧凑横拼）、分段 `:prompt` 挂图矩阵与 GPU 三合一客观质检框架。
