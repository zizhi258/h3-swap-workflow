# MiniMax-H3 (`tela`) 高保真视频换脸与换装全流程 SOP（RTX 5070 Ti 16GB 实战定稿 v2.2）

> 沉淀自多条长视频全流程与 `tela v0.6.2` 无损潜空间接力对照实验，覆盖一镜到底零闪烁 `--extend:5` + `tela decode`、去伪人自然口型、防 `push-in` 放大漂移、长视频精华高光筛选、分段防串色、三合一 GPU 客观体检与 `--facefix` 无感回填。新会话只需读本文件即可零试错复现。

---

## 一、本机固定环境与内置工具路径

| 组件 | 固定路径 | 说明 |
|---|---|---|
| **Tela CLI** | `C:\project\tela-windows-x86_64-0.5.20--50系cu134\bin\tela.exe` | `v0.6.2`（Blackwell `sm_120` `cu134` `abi v5`，含 `--extend` 无损潜空间、`--prefix-noise-aug`、`tela decode`） |
| **FFmpeg / FFprobe** | `C:\project\tela-windows-x86_64-0.5.20--50系cu134\bin\ffmpeg.exe` | 同目录含 `ffprobe.exe` |
| **模型根目录 (`--models`)** | `C:\project\ComfyUI-aki-v3.2\ComfyUI\models` | 含 `minimax-h3-ref2va-nvfp4`、`pika_h3_flex_ref2va_v1_bf16`、`qwen3vl_32b_minimax_h3_nvfp4_awq`、`minimax_h3_video_vae_int8_convrot` |
| **NVMe 溢出目录** | `C:\tela_spill` | 防 32GB 内存颠簸必传 `--spill-dir C:\tela_spill` |
| **GPU 体检隔离 Python** | `C:\project\minimax-h3-tela-swap\.venv\Scripts\python.exe` | `insightface 2.2` + `onnxruntime-gpu 1.32.0` + `buffalo_l` + CUDA 13/cuDNN 9（`30–45 FPS`） |
| **DSH 调度器** | `%USERPROFILE%\.gemini\config\skills\dsh-operations\scripts\dsh-supervisor.mjs` | 默认 `opencode-go / deepseek-v4.1-flash`（`high`），支持配额受限时 `--patch` 临时切换 `cpa` |
| **内置可复用脚本** | `%USERPROFILE%\.gemini\config\skills\minimax-h3-tela-swap\scripts\` | `audit_clip_gpu.py` / `audit_motion_framing.py` / `audit_mar_gpu.py` / `validate_h3_prompts.py` |

---

## 二、角色分工铁律

- **主调度 Agent**：素材转码切片、生成客观人脸/张嘴时间线与 **640×360/格高清图**、调度 `tela.exe`、跑本地 GPU 三合一客观体检与 `--facefix`、无感拼接交付；**不做人工识图与手写 H3 提示词**。
- **DSH 子代理（`deepseek-v4.1-flash`）**：负责高清看图建档（服装真实版型、逐段姿势/运镜/露肤实录）、编写六段式提示词与关键帧视觉验收。
  - 一律通过 `node "...\dsh-supervisor.mjs" run --job <id> --state-dir <dir> --prompt-file <utf8_no_bom> --cwd <dir> --max-steps 50` 调用，最多 3 路并发；
  - **`reasoningEffort` 按任务分层（零画质妥协省额度）**：
    - **默认 `high`（严禁降档）**：Phase 0 服装/参考图高清建档、Phase 1 编写六段式 H3 提示词、疑难失败段排障、以及 **Phase 4 露胸/露下体/遮裆/男主下体与串色敏感段复检**；
    - **按需挂 `--patch ...\dsh-operations\patches\effort-low.patch.yml`**：长视频总览粗筛选窗、Phase 4 常规外观/构图复检（已有 GPU 三合一客观体检兜底）、以及 `validate_h3_prompts.py` 报出的字面小修（删禁词/控字数）；
  - **单会话防膨胀熔断**：每子任务独立短会话，默认 `--max-steps 50` 触发 `aborted_max_steps` 时直接中止并拆任务，禁止在同一会话无限续接；
  - 单次喂图 **≤ 2 张**、总宽 `1280px`；涉及露肤、姿势或面部细节核查时**必须用 2×2 或 2×4（每格 `640×360`）高清大图**，严禁只靠 `320×180` 小缩略图下结论，且要求不自我审查地如实报告。

---

## 三、六阶段端到端标准流程

### Phase 0：纯 ASCII 工作区 + 参考图分流 + 真实服装建档

1. **纯 ASCII 目录**：所有中间视频、参考图、脚本放 `C:\tela_work\<job>\`（Windows OpenCV 不支持中文路径）；仅最终成品同步复制到用户中文桌面目录（含中文的 `.ps1` 须 UTF-8 with BOM）。
2. **人物参考图分流**：
   - 喂 `tela`：`1024×1024` 紧裁大头正脸（脸占 50–70%），显式传 `:0.92mp`；
   - 喂 `InsightFace` 建库：**带留白原图**（极度紧裁齐刘海易报 `No face detected`）。
3. **服装参考图高清建档**：先缩至 1280px 交 DSH 如实记录版型——是否露胸/露乳头、是否开裆/无内裤、袜饰是否保留并显式绑定 `<Subject 1>'s own two legs`（如无需白丝则先物理裁除腿部再喂 `tela`）。

---

### Phase 0.5（可选）：超长视频「精华片段模式」（Highlight Mode）

当原始素材长达 10–60 分钟、用户只需制作高光精华时，严禁从头到尾盲跑：
1. **1 分钟客观初筛**：按 1–2 FPS 快速扫描全片，用 `.venv` `buffalo_l` 统计连续窗口的**人脸面积占比、正面度（yaw/pitch）、画面清晰度、嘴部 MAR 活跃度与切镜边界**；
2. **输出 Top 6–10 候选高光表**：拼出 `640×360/格` 高清预览图 + 起止时间码 + 评分，供用户勾选 2–4 段（每段 15–45 秒，合计 1–2 分钟）；
3. **精准贴切镜切片 + v2.2 无损接力**：每段高光内部按连续镜头走 `--extend:5` 无损潜空间一镜到底，交付独立高光成片 + 可选硬切/音画衔接精华合集。

---

### Phase 1：切镜检测 + `17k+5` 分段（`5` 帧潜空间重叠）+ 客观时间线 + DSH 逐段写词 + 自动硬校验

1. **引导片规格与切镜分组**：统一转 `1312×736 @ 24fps`（`libx264 -crf 16 -pix_fmt yuv420p`），先做帧差切镜检测区分**连续长镜头**与**真实硬切**：
   - **同一连续镜头内**：每段对齐 `17k+5`（推荐 `277f` = 3 窗 = 11.54s），相邻段预留 **`5` 帧重叠**（步长 `272f`，精确匹配 H3 最小潜空间 `--extend:5` 网格，标记 `joinPrev: "extend5"`）；
   - **真实硬切点 / 无脸特写切镜处**：断开 `--extend` 链（`joinPrev: "hard"`），防止长链误差累积与跨机位污染。
2. **短窗数公式**（`--window-frames 107 --window-overlap 22`，步长 `85f`）：
   - `W = 1`（`frames <= 107`），否则 `ceil((frames - 107) / 85) + 1`；`||` 数量 = `W - 1`（`277f`→3 窗、`209f`→3 窗、`192f`→2 窗、`124f`→2 窗）。
3. **写词前必做两项前置 Grounding**：
   - 用 `.venv` `buffalo_l` 扫出每段逐窗**人脸出现时间区间（`face_sec_range`）与嘴部开合 `MAR` 峰值**；
   - 每段生成专属独立高清接触表（关键姿势/露肤段用 `640×360/格`），连同人脸/张嘴 JSON 一起喂给 DSH，避免多子段共用一张整段缩略图导致写错帧范围。
4. **提示词五条血律（由 `scripts/validate_h3_prompts.py` 强制校验）**：
   - **长度与格式**：UTF-8 无 BOM、无代码块、每窗严格 `2,000–2,520` 字符、6 段头顺序齐全、每窗 `[Shot 1]`、零跨段全局帧号 `Fxxxx-Fxxxx`。
   - **零禁词**：零否定词（`no/not/never/without/avoid/forbid/do not/don't/cannot/prevent/zero/unwanted/revert/bleed/mix/swap/blur/distort/flicker/drift/artifact/hallucinate`）、零原演员特征词、零过曝妆容词（统一 `soft natural lips, natural fair skin`）、**零伪人大嘴词**（严禁 `wide open / mouth wide / gaping / tongue out / tongue showing / tongue lifting / lips wide apart / jaw dropped`）、零 `toy/prop`、零 `(S1)`/`<d>`。
   - **去伪人自然口型 + 景别分层防放大漂移（v2.2 核心）**：`<Subject 1>:` 行用 `natural proportional mouth parting, live facial expressions, eyebrows, eye gaze, blinking, breathing, torso posture and hand movements attribute_transfer from <Video 1>`；`<Video 1>:` 行写 `attribute_transfer`。**宽景 / 中全景 / `--extend` 长链**口型严格控制在 **10–15 词以内**（`softly parted lips, natural petite mouth opening, relaxed lip corners`），严禁写入 `upper teeth visible / nasolabial / cheek tension / mouth interior` 近景微解剖词，且**静态宽景严禁虚构 `push-in / zoom in / close-up`**（必须统一用 `validate_h3_prompts.py --wide-shot` 强拦截，原片真推镜才传 `--allow-push-in`）；仅**中近景 / 大特写**补充颊颌联动与微齿阴影。
   - **原片露肤、正文服装锚定与男主原貌保真**：原片露胸写明 `bare breasts, areolae and nipples uncovered`；若服装挂 `:prompt` 且原片裸露，`detailed_description` 正文必须明写核心服装件（如 `white satin obi sash / floral kimono sleeves`）防紧贴裸体原片时丢衣；原片露下体/无裙摆的段落**全文严禁出现 `dress / skirt / hem`**；男主入画部位独立成行 `The male partner's body: fully_preserved - ... kept as living anatomy in <Video 1>.`（句末写 `in <Video 1>.` 勿带冒号）。
   - **0 人脸无头段防塞脸**：正文中零出现 `hair / braids / face / mouth / expression`，用正向句写明头在画面顶边之上。

---

### Phase 2：73 帧（3 秒）基准门禁（强制）

新人物或新服装先切 1 段最有代表性的 **73 帧**（露脸+上身+腿部优先），单窗 `--window-frames 0` 配 `guide:0.40mp` 跑 2 分钟：
1. 跑 GPU ArcFace（`s_target` 期望 `0.50–0.70`、`s_source < 0.10`）+ 嘴部 `MAR` 确认张嘴动态不冻平；
2. 过 DSH / 用户肉眼确认像度、自然唇色、服装与露肤归属满意后再全量开跑。

---

### Phase 3：Pass 1 无损潜空间链式接力渲染（5070 Ti `tela v0.6.2` 黄金参数）

```powershell
# 连续镜头第 1 段（无 --extend）与后续接力段（加 --extend prev.safetensors:5:no-audio --prefix-noise-aug 0.08）
tela.exe render `
  --models C:\project\ComfyUI-aki-v3.2\ComfyUI\models `
  --checkpoint minimax-h3-ref2va-nvfp4.safetensors `
  --lora pika_h3_flex_ref2va_v1_bf16.safetensors:1.0:branch `
  --knots 1.0,0.972973,0.923077,0.8,0.571429,0.333333,0.0 `
  --spark on `
  --ref <char_face_1024>:0.92mp `          # 0人脸纯下身段改为 :0.92mp:prompt
  --ref <outfit_full>:0.45mp `             # 露下体/防红染段改为 :0.65mp:prompt
  --ref <guide_seg>:0.40mp `               # v2.2 稳妥默认（防 0.45mp 在大脸段串原脸并沿 --extend 传染；漂移段由看门狗升 0.48mp）
  --quant dit=nvfp4a8 --quant attn=fp8 `
  --vram-budget 14500mb --ram-budget 18gb --spill-dir C:\tela_spill --preload-codecs off `
  --size 1312x736 --audio forced --seed 42 `
  --window-frames 107 --window-overlap 22 --window-blend warmup:4:5 `
  --extend <prev_seg.safetensors>:5:no-audio `                           # 同镜头第2-4段必加（单链≤4段，不传 --prefix-noise-aug 防噪点黑斑雪崩）；镜头首段省略
  --decode=off `
  --prompt @<prompt.txt> `
  -o <seg.safetensors>
```

**关键调优与避坑**：
- **6 步 LoRA 单链长度硬上限（`≤ 4 段` / 约 `30–45 秒`）**：实测 6 步蒸馏 LoRA 叠加 `--prefix-noise-aug 0.08` 连续 `--extend` 超过 5–6 跳后必爆发潜空间高频噪点雪崩（腿部出现尸斑状黑点、暗部背景布满椒盐雪花）。因此**严禁超 4 段硬连，且默认不传 `--prefix-noise-aug`**，皮肤词删掉 `pores` 改 `natural matte smooth human skin`；超长视频直接按 30–45s 拆多条高光短链，链间用硬切或 0.4s 黑场淡入淡出衔接；
- **单段即时双看门狗（防串原脸与漂移顺链传染）**：链式渲染每完成 1 段先 `tela decode` 单段快检（~15 秒），同时盯两道门禁：① **防串脸**（`valid_faces >= 30` 且 `af < 0.45` 或 `s_src > 0.22` → 立即降 `guide:0.35mp` + 换 seed 重跑，若仍低则严禁带病交棒，后续对该段补 `--facefix`）；② **防景别/动作漂移**（`zoom_err_max > 0.38` 或 `flow_cos_median < 0.22` → 提 `guide:0.48mp` + 换 seed 重跑）；
- **内存分档容错**：`277f` 链式段按 `18gb → 16gb → 20gb → 14gb` 重试；出片 `.safetensors` 保留作断点续跑；
- **顽固近景无脸段逃生舱**：若纯下身特写段在多窗 `warmup` 下仍出现动作反向漂移（Motion QA `flow_cos_median < 0.25`），**不要用无遮罩 `--canvas`**（流匹配 6 步会锁死原衣光腿不换装），直接拆成 `107f` 单窗（`--window-frames 0`）+ **`--ref <guide>:0.75mp` + `--ref <outfit>:0.45mp` + `--ref <char_face>:0.92mp:prompt`**。

---

### Phase 4：串行 GPU 三合一客观体检 + Pass 2 `--facefix`

`tela.exe` 完全退出后，串行运行三大体检（每段合计仅 ~20 秒）：
1. **`audit_clip_gpu.py`（GPU ArcFace）**：统计逐帧 `s_target` / `s_source` / `delta`，标记 `< 0.38` 低分窗；
2. **`audit_motion_framing.py`（P0 抗换装动作/运镜自检）**：硬门禁 `flow_cos_median < 0.25` / `flow_cos_p10 < -0.10` / `zoom_err_max > 0.25` / `r_face_p90 > 0.30` / `extra_face_samples > 30`，第一时间拦截动作跑偏、漏拉远或无脸段误画人脸；
3. **`audit_mar_gpu.py`（106 点嘴部开合 `MAR`）**：核查 `std_ratio` 与 `open_match`，防面瘫闭嘴。

**按需 Pass 2 `--facefix`**：
- 仅对有效人脸 ≥ 4 帧且均值 `< 0.38` 的 73f 子窗（6 帧重叠）触发；双人露脸段互扣对方脸部遮罩防串脸；
- 小窗预算用 **`--vram-budget 10gb --ram-budget 8gb`**（备选 `8gb/6gb`、`12gb/10gb`），`--mask ...:grow=0 --denoise 0.65`（顽固 `<0.28` 可试 `0.75`）；
- **防跳帧三铁律**：FFmpeg 严禁用 `-ss` 放 `-i` 前，必须 `trim=start_frame=S:end_frame=E,setpts=PTS-STARTPTS`；回填严禁 OpenCV 随机 seek，必须顺序解码 + **6 帧余弦时间羽化**；且仅当复检 **`gain >= +0.05`** 才接受回填。

---

### Phase 5：`tela decode` 无损统一解码与交付

- **同一连续镜头**：直接运行 `tela decode seg1.safetensors seg2.safetensors:overlap=5 ... -o shot.mp4 --models ... --quant vae-video-dec=int8 --vram-budget 14500mb --ram-budget 20gb --spill-dir C:\tela_spill --crf 16 --pix-fmt yuv420p` 一次解码成无接缝视频（**严禁再用像素空间 6 帧 Alpha 叠化**）；
- **块间 / 镜头间拼接**：若超长镜头分块解码，两块已在潜空间连续，直接在重叠区切齐硬接或 2 帧微对齐；不同机位硬切直接 concat；最后统一封装原片完整音轨（`libx264 -crf 16, yuv420p, aac 192k, +faststart`），校验总帧数 = 原片帧数后同步交付桌面并对总成片跑最终全长 GPU ArcFace + 接缝跳变终检。

---

## 四、高频故障速查表（v2.2 血泪汇总）

| 现象 | 根因 | 一键解法 |
|---|---|---|
| `guide:0.30mp` 同人种活表情段在大幅运镜或同房间切镜处“重画房间/动作和原片完全不像”（`flow < 0.20`） | `0.30mp` 空间 token 较少，遇到大幅运镜或颜色相近但机位已切换的同房间硬切（直方图阈值漏检）时，DiT 易沿 `--extend` 惯性自造新房间与姿态 | ① 切镜检测须结合像素帧差而非仅颜色直方图，同房间切镜处必须断开 `--extend`；② 快检若出现 `flow < 0.25` 立即将 `guide` 升回 `0.38–0.42mp` 锚回原片运镜与背景，绝不放行 `flow < 0.20` 的自造画面 |
| 横躺/仰卧镜头人脸倾角达 60°–90°，模型放弃换脸直接穿透原演员脸（`af < 0.20, flow > 0.85`） | MiniMax-H3 视频 DiT 内部仅对正立人脸有强注意力先验，大角度旋转后找不到匹配块；且**仅旋转参考图完全无效**（实测 `af=0.013`） | **v2.4 视频 90° 旋正换脸法**：切片前用 FFmpeg `transpose=1`（顺时针 90°）或 `transpose=2`（逆时针 90°）将 `1312×736` 旋成等像素 `736×1312` 竖屏使人脸正立，配合竖屏方位提示词与 `--size 736x1312` 渲染，解码后再反向 `transpose` 旋回 `1312×736`（实测 `C10` 从 `0.048` 跃升至 `0.371` 闭眼分，黑发白皮与换装一次到位） |
| 宽景成片像度很高但表情僵硬像“瞪眼木头人”，原片闭眼/皱眉高潮完全没还原 | `subject_definitions` 写了 `large dark brown eyes` + 全片套了 `relaxed lip corners` 淡定模板、漏写闭眼/皱眉/仰头情绪；若只补活表情词而在同人种 `guide:0.40mp` 下又会抄原演员脸 | **v2.3 活表情黄金配方**：① 删 `large dark brown eyes` 与 `relaxed lip corners`，按高清图逐窗实写 `eyelids squeezed tightly shut / brows knitted / head tilted back / warm smile` 等真实神态；② **同人种活表情段将引导改为 `guide:0.30mp` + `char_face:0.92mp`**（实测闭眼高潮段 `af=0.481, src=0.141`，兼得纯正目标脸与 100% 活表情） |
| 长片每隔 8–12 秒“重影闪一下 / 明暗跳变” | 多段独立扩散轨迹在像素空间做 6 帧 Alpha 叠化，段尾漂移与下段起点强行叠加 | 升级 `tela >= 0.6.2`，同镜头改用 `--decode=off` + **`--extend prev.safetensors:5:no-audio`** + **`tela decode :overlap=5`**（实测接缝跳变从 `+53` 直降至 `-1.2`） |
| 连续 `--extend` 超过 5–6 段后，腿部布满灰黑斑点（尸斑感）、暗背景出现椒盐雪花 | 6 步蒸馏 LoRA 叠加 `--prefix-noise-aug` 在长链中逐跳放大高频残差，叠加提示词 `pores` 词放大皮肤颗粒 | ① 6 步 LoRA `--extend:5` **单链严控 `≤ 4 段`（30–45s）**；② **去掉 `--prefix-noise-aug`**；③ 提示词删 `pores` 改 `natural matte smooth human skin`；超长片拆多条高光短链用 0.4s 黑场过渡 |
| 启用 `--extend` 后某段串原脸并把原脸传染给下游段落 | 仰头/贴边帧上 `guide:0.45mp` 分流 `<Picture 1>` 拉力，且未做串脸拦截就交棒 | 默认保持 `guide:0.40mp` + 每段快检串脸看门狗（`af < 0.45` 或 `s_src > 0.22` 降 `0.35mp` 换 seed 重跑，严禁带病交棒），解码后对局部低像度窗补 `--facefix` |
| 跨骨相换脸出现硅胶娃娃“巨型粉红 O 型嘴 / 平面舌头贴片”伪人感 | 提示词含 `wide open / gaping / tongue showing` 强迫 DiT 在亚洲小脸画大嘴洞 | 全片禁写夸张大嘴/吐舌词，改用 `softly parted lips, natural petite mouth opening, relaxed lip corners` |
| 宽景段躯干左/右倾或平摊腿姿漂移居中，甚至人物前倾凑近镜头 | 宽景中写入 `upper teeth visible / nasolabial / cheek tension` 等近景微解剖长句，抢占 DiT 注意力 | 宽景段严格用 `--wide-shot` 校验，口型压至 10–15 词以内并明写左/右倾与腿姿；近景微解剖词仅限特写段 |
| 动作紧跟原片后，腰带/袖饰等 `:prompt` 服装神秘消失 | `outfit:0.65mp:prompt` 仅在 `subject_definitions` 提了一句，正文未复现 | 在每窗 `detailed_description` 正文显式写出核心服装件（如 `above the white satin obi sash around her waist`） |
| 运动时面瘫、该张嘴不张嘴 | `guide:0.23mp` 把仰拍人脸压成 4 token 抹平嘴唇 + 缺 `attribute_transfer` | 升 `guide:0.40mp` + `<Subject 1>/<Video 1>` 均补 `attribute_transfer` + 正文写自然微张随 `<Audio 1>` 同步 |
| 原片露胸/露下体被红裙白蕾丝盖住 | 服装图建档自我审查写成遮盖长裙 + 提示词含 `dress/skirt/hem` + `outfit:0.65mp` DiT 硬贴 | 高清建档如实描述 + 删光 `dress/skirt/hem` + 下身段改 `outfit:0.65mp:prompt` |
| 男主龟头被染成吓人亮红色 | 高饱和红丝绒/红蝴蝶结 DiT 视觉 token 跨区串色 | 下身段改 `outfit:0.65mp:prompt` + 男主行锁定自然肤色 `living anatomy in <Video 1>.` |
| 0 人脸纯下身段凭空画脸 / 动作反向 | `outfit` 改 `:prompt` 后 `char_face:0.92mp` 成 DiT 唯一视觉图，或正文写了发辫/头脸词 | 0 人脸段把主脸图也改 `char_face:0.92mp:prompt` + 正文禁写 `hair/braids/face/mouth` |
| 近景无脸段多窗仍漂移，且 `--canvas` 不换装 | 6 步流匹配下无遮罩 `--canvas` 跳过高噪换装步 | 改纯 `Ref2VA` 拆两段 `107f` 单窗 + `guide:0.75mp` + `outfit:0.45mp` + `face:prompt` + 5f 羽化 |
| DSH 看错姿势（骑乘看成站立）或漏看露胸 | 只喂了 `320×180` 4×4 缩略图 | 关键段抽 `640×360/格` 高清大图核查，连同客观人脸/MAR 时间线一起下发 |
| `--facefix` 小窗报 `0.00 GiB headroom` | 默认 `vram=14500mb` 预占过多主机内存 | `--facefix` 专用 `--vram-budget 10gb --ram-budget 8gb`（多档自动回退） |
| 379f VAE 解码差内存 | `--ram-budget 14gb` 压太低或系统长时间未释放压缩内存 | 长段优先 `20gb`；若仍卡可直接拆 `209f + 192f` 安全短段（解码需求减半至 `0.55 GiB`） |
