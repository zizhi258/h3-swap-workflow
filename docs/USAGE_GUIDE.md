# MiniMax-H3 视频换脸与参考图工作流使用手册（v2.3）

> 适用环境：Windows + RTX 5070 Ti 16GB + 32GB RAM · `sfumato-ai/tela v0.6.2+` · 本地 DSH (`deepseek-v4.1-flash High`) · ComfyUI Krea2 QuadView

---

## 一、三大核心 Skill 一览

安装脚本 `.\scripts\install-skills.ps1` 会将以下 3 个 Skill 同步安装至本机 `~/.gemini/config/skills/` 与 `~/.dsh/skills/`：

| Skill 名称 | 职责 |
|---|---|
| **`h3-ref-asset-prompts`** | **视频/图片 → 一键自动生成参考图资产**：CPU 抽帧初筛 → 聚焦裁切放大参考脸 → DSH 写 Krea2 提示词 → 操控本机 ComfyUI (`127.0.0.1:8188`) 出图 → C2 胸部去塑料写实精修 → 最小通道 RGB 白带精裁 → 自动去残影紧凑横拼 |
| **`minimax-h3-tela-swap` (v2.3)** | **视频换脸/换装全流程生产主规范**：`tela v0.6.2+` 无损潜空间 `--extend:5`（单链 `≤ 4` 段零黑斑）+ `tela decode` 一镜到底、同人种活表情黄金配方（`guide:0.30mp` + 逐窗实写闭眼/皱眉/情绪）、超长视频精华高光模式、分段 `:prompt` 防遮裆防红染、GPU 三合一客观体检与 `--facefix` 局部精修 |
| **`dsh-operations`** | 本地 DSH 并发监督（`dsh-supervisor.mjs`，含 `--max-steps 50` 熔断）、`640×360` 高清看图核查红线、推理档位分层与双轨溢出兜底 |

---

## 二、场景 1：一键生成人物/服装参考图资产

提前启动本机 ComfyUI（`http://127.0.0.1:8188`），直接发送以下模板给 Agent：

### 1. 从视频/图片生成整套资产（人物正常/色色 + 服装正常/色色）
```text
按 h3-ref-asset-prompts，根据以下素材并用本机 ComfyUI 生成整套资产（人物资产正常版+色色版、服装资产正常版+色色版）：
- 素材路径：<VIDEO_OR_IMAGE_PATH>
- 保存目录：<OUTPUT_ASSET_DIR>
```

### 2. 仅生成人物资产或遮脸白人台服装资产
```text
按 h3-ref-asset-prompts，根据这个视频自动抽最佳帧并用本机 ComfyUI 生成【人物资产色色版正脸特写 / 遮脸人台服装资产色色版紧凑横拼】：
- 视频路径：<VIDEO_PATH>
- 保存目录：<OUTPUT_ASSET_DIR>
```

---

## 三、场景 2：视频换脸 / 换装全流程（v2.3 活表情 + 无损一镜到底）

### 1. 超长视频「精华片段模式 · AI 2 分钟初筛点菜」（10–120 分钟长片强烈推荐）
```text
按 minimax-h3-tela-swap SOP v2.3「精华片段模式」处理这条长视频，先不要整片渲染：
- 目标长视频：<VIDEO_PATH>
- 人物原图：<CHAR_FACE_PNG>
- 人物服装：<OUTFIT_PNG>（或注明“纯换脸保留原片服装”）
- 目标总时长：约 3–6 分钟精华
- 露肤与表情原则：露肤忠于原片；按 v2.3 逐窗实写闭眼/皱眉/微笑/仰头等真实活表情（同人种默认 guide:0.30mp 防串原脸），无夸张大嘴伪人感
- 第一步：先用本地 GPU 客观扫描全片，筛出正脸清晰、0 切镜、视角佳的 Top 16–20 候选高光，输出 640×360 高清预览图 + 时间码评分表给我挑选；
- 第二步：我勾选后，先跑 73 帧门禁确认，再按 v2.3 无损 --extend:5 短链（每段 3 子段 / 34.2s）出片并合成 0.35s 黑场过渡精华合集。
```

### 2. 短中片制作（≤ 5 分钟）
```text
按 minimax-h3-tela-swap SOP v2.3 与 dsh-operations 执行无损换脸换装：
- 目标视频：<VIDEO_PATH>
- 人物原图：<CHAR_FACE_PNG>
- 人物服装：<OUTFIT_PNG>（注明是否保留袜饰，或纯换脸）
- 露肤与表情原则：原片露胸就露胸、下体与男主部位忠于原片；按 v2.3 活表情配方（逐窗实写真实眼神/闭眼/情绪，同人种 guide:0.30mp，跨人种 guide:0.40mp）
- 连续性要求：同镜头用 tela v0.6.2+ 无损 --extend:5 + tela decode（6 步 LoRA 单链严控 ≤4 段、不加 --prefix-noise-aug 防噪点黑斑，超长镜头拆 30–45s 短链以 0.35s 黑场过渡）
- 流程：先跑 Phase 2 的 73 帧样片给我确认，通过后再全量跑完并交付到视频同目录。
```

### 3. 指定时间段精华精做
```text
按 minimax-h3-tela-swap SOP v2.3 与 dsh-operations，只换以下指定时间段并交付精华合集：
- 目标视频：<VIDEO_PATH>
- 指定片段：08:12–08:46、21:30–22:04、45:10–45:44
- 人物原图：<CHAR_FACE_PNG>
- 人物服装：<OUTFIT_PNG>
```

---

## 四、局部返修快捷口令（无需重跑整片）

- **表情发僵 / 像瞪眼木头人**：
  > 「`Cxx` 表情偏僵，按 v2.3 活表情规范删掉 `large dark brown eyes` 与 `relaxed lip corners`，对照 640×360 图逐窗补写真实闭眼/皱眉/仰头情绪，并以 `guide:0.30mp + char_face:0.92mp` 重跑该段。」
- **段间出现闪烁/重影，或镜头越推越近**：
  > 「确认 `sXX` 已通过 `--wide-shot` 校验（无 `push-in` 与近景微解剖词），同镜头改用 `tela v0.6.2` `--extend:5:no-audio`（不传 `--prefix-noise-aug`）+ `tela decode :overlap=5` 重跑。」
- **腿部或暗部出现灰黑斑点 / 椒盐噪点**：
  > 「检查 `--extend` 单链是否超过 4 段、是否误传了 `--prefix-noise-aug` 或提示词含 `pores`；严控单链 ≤4 段、关 `prefix-noise-aug`、皮肤改 `smooth natural matte human skin` 后重渲。」
- **某几秒脸不像 / 局部掉脸**：
  > 「`0:20–0:24` 脸像度低，用精确 `trim=start_frame:end_frame` 切片单独跑 `--facefix`（6 帧余弦羽化，仅 `gain >= +0.05` 才回填）。」
- **露胸/露下体被盖住或出现红染串色**：
  > 「删净 `dress/skirt/hem`，将该段服装参考改 `:0.65mp:prompt`（正文保留核心腰带/袖饰锚定）重渲。」
