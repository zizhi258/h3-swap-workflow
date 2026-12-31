---
name: minimax-h3-tela-swap
description: 使用 sfumato-ai/tela (v0.6.2+) 运行 MiniMax-H3 (Ref2VA / Viggle Remake) 进行高保真长视频换脸与角色/服装替换的全流程实战指南（RTX 5070 Ti 16GB 定稿 v2.4）。涵盖无损潜空间 --extend:5 + tela decode 一镜到底零闪烁接力（单链≤4段零黑斑）、同人种活表情不木头人配方（guide:0.30mp + 逐窗实写闭眼/皱眉/情绪）、横躺大旋转角 90° 旋正渲染再旋回（736×1312）、长视频精华高光筛选模式、分段 :prompt 防串色与防无头段塞脸、GPU 三合一客观体检与精确帧切片 --facefix 局部精修。
version: 2.4.0
---

# MiniMax-H3 (`sfumato-ai/tela`) 视频换脸与角色替换实战 Skill（v2.4）

本 Skill 为本机 H3 视频换脸/换装的**唯一生产主规范**（人物三视图/正脸/服装人台资产生成提示词已拆分至独立 Skill `h3-ref-asset-prompts`；DSH 调度与看图规范见 `dsh-operations`）。

按需查阅配套文档与脚本（全部已对齐 v2.2，零参数冲突）：
- **本机 5070 Ti 六阶段端到端 SOP（开干必读）**：[references/production-sop-5070ti.md](references/production-sop-5070ti.md)
- **六段式活表情 / 露肤 / 双人 / `--facefix` 提示词模板**：[references/prompt-templates.md](references/prompt-templates.md)
- **CLI 实战命令与分段挂图配方**：[references/cli-recipes.md](references/cli-recipes.md)
- **内置可复用质检与校验脚本**：`scripts/audit_clip_gpu.py`（GPU ArcFace）、`scripts/audit_motion_framing.py`（P0 抗换装动作/运镜自检）、`scripts/audit_mar_gpu.py`（106 点嘴部开合 MAR）、`scripts/validate_h3_prompts.py`（六段式硬规校验器）

---

## 1. 模式快速决策树

| 场景 | 推荐配方 | 核心要点 |
|---|---|---|
| **长视频单人/双人换脸+换装（主战 v2.2）** | `Ref2VA` + `107f/22ov` + `warmup:4:5` + `guide:0.40mp` + `--decode=off` + 同镜头 **`--extend:5:no-audio`（单链严控 ≤4 段 / 30–45s，不传 `--prefix-noise-aug`）** + `tela decode` | 30–45s 精品连续段内一镜到底零闪烁、零高频噪点黑斑；超长片拆多段 30–45s 高光短链，段间用 0.4s 黑场过渡 |
| **超长视频精华片段模式（Highlight Mode）** | GPU 客观扫脸/清晰度/正脸视角/切镜出 Top-K 候选 → 人工挑 2–4 段高光 → v2.2 无损接力出片 | 把算力集中砸在正脸清晰、互动节奏最佳的 15–45s 黄金片段，1/4 耗时拿 95% 成片观感 |
| **横躺大旋转角镜头（人脸倾角 > 55°–90°）** | **v2.4 视频旋正换脸法**：FFmpeg `transpose=1/2` 把引导片旋正至 `736×1312` 竖屏 → 正立 `<Picture 1>` + `--size 736x1312` 正常换脸 → 出片后逆向 `transpose` 旋回 `1312×736` | 实测证伪“仅旋参考图”（`af=0.013` 无效），证实瓶颈在 DiT 正立视频人脸先验；视频旋正后同段像度暴涨 **7.4×**（`0.048→0.371` 闭眼分）且总像素与 32 对齐零损 |
| **短片单人纯换人（≤20s）** | `Viggle Remake` (`--preset viggle-remake`) | 参考图紧贴输出帧，减少原视频串脸 |
| **主体已换好，局部几秒像度 < 0.38** | `--canvas` + `--mask ...:grow=0` + `--facefix` (`--denoise 0.65`) | 仅重绘裁切脸框，精确 `trim=start_frame:end_frame` + 6 帧余弦羽化回填 |
| **顽固近景无脸段动作漂移（逃生舱）** | 拆 `107f` 单窗（去 `warmup` 漂移累积）+ `guide:0.75mp` + `outfit:0.45mp` + `face:prompt` | 勿用无遮罩 `--canvas`（流匹配 6 步会锁死原衣不换装）；高分辨率引导单窗 Ref2VA 兼顾动作锁死与换装 |

---

## 2. 分段挂图矩阵（防面瘫、防遮裆、防亮红串色、防无头段塞脸）

> 底层机制：`tela` 按 `32×32 px = 1 token` 压缩；引导视频压到 `:0.23mp` 时仰拍/中景人脸仅剩 ~4 token、嘴唇不到半个 patch，必出面瘫闭嘴。主脸图必须显式写死 `:0.92mp`（防 Studio/多图隐式降档）。

| 镜头类型 | 主脸参考 `<Picture 1>` | 服装参考 `<Picture 2>` | 引导视频 `<Video 1>` | 解决的核心坑 |
|---|---|---|---|---|
| **露脸 + 上身服装/头饰段** | `char_face_1024.png:0.92mp` | `outfit.png:0.45mp` | 跨人种 `0.40mp`；**同人种活表情段 `0.30mp`** | 跨人种防面瘫；**同人种（如亚裔换亚裔）配活表情词必须用 `0.30mp`**，既高于 `0.23mp` 防面瘫又切断原演员五官抄袭（实测 `src` 从 `0.69` 降至 `0.14`） |
| **露脸 + 下身裸露/隐私交互段** | `char_face_1024.png:0.92mp` | `outfit.png:0.65mp:prompt` | 跨人种 `0.40mp`；**同人种活表情段 `0.30mp`** | 保留腰带/袖饰不盖裆不红染；同人种高潮闭眼/皱眉段 `0.30mp` 兼得高像度与 100% 活表情 |
| **全程 0 人脸纯下身段** | `char_face_1024.png:0.92mp:prompt` | `outfit.png:0.65mp:prompt` | `guide.mp4:0.40mp` | 防主脸图成为 DiT 唯一视觉图导致模型强行往腿间塞人脸、顶偏运镜 |
| **顽固近景无脸漂移段（逃生舱）** | `char_face_1024.png:0.92mp:prompt` | `outfit.png:0.45mp` | `guide_107f.mp4:0.75mp`（单窗） | 消除多窗累积漂移，高分辨率引导强锁腿部动作同时完整换上白丝与上衣 |

---

## 3. 五大核心铁律（Strict Never-List）

1. **提示词长度与结构**：每窗严格 `2,000–2,520` 字符、顺序含完整六段头、每窗用 `[Shot 1]`、跨窗用 `||` 分隔（严禁写全局帧号 `Fxxxx-Fxxxx` 或跨段 `[Shot 2+]`）。
2. **零否定词 / 零原演员词 / 零过曝妆容词 / 零伪人大嘴词**：`cfg=1.0` 下严禁 `no/not/never/without/avoid/do not/zero/blur/drift/artifact` 等否定词；严禁提及原演员服装/发型/纹身；唇肤统一 `soft natural lips, natural fair skin`（禁 `glossy/coral-red/blush/porcelain/lipstick`）；**全片禁写** `wide open / mouth wide / gaping / tongue out / tongue showing / tongue lifting / lips wide apart / jaw dropped`（跨骨相必出硅胶娃娃大圆孔伪人嘴）；`--audio forced` 下严禁 `(S1)` 与 `<d>` 标签。
3. **去伪人自然口型 + 逐窗实写活表情 + 景别分层防放大漂移（v2.3 核心）**：`<Subject 1>:` 行锁定 `<Picture 1/2>` 静态五官/造型后，统一接 `exact eye closure, eyelids, eyebrows, gaze direction, head tilt, live emotional expressions, natural proportional mouth parting, breathing, torso posture and hand movements attribute_transfer from <Video 1>`；`<Video 1>:` 行用 `attribute_transfer` 锚定真实运镜、躯干偏移、真实表情与口型同步。
   - **严禁把所有窗口套成“呆萌瞪眼模板”（v2.3 血泪规）**：`subject_definitions` 勿写强迫睁眼的 `large dark brown eyes`（改中性 `delicate dark eyebrows, slender nose, soft natural lips`），`detailed_description` **禁止套用 `relaxed lip corners` 淡定模板**，必须照高清接触表**逐窗如实写出原片的闭眼/半闭眼/皱眉/仰头/羞笑/喘息神态**（如 `eyelids squeezed tightly shut, dark brows knitted in intense climax, head tilted back gasping`）；同时在**同人种（亚裔换亚裔）活表情段将引导降到 `guide:0.30mp`**，彻底解决“写闭眼就抄原演员脸、不写闭眼就成瞪眼木头人”的死结。
   - **宽景 / 中全景 / 链式 `--extend` 连续镜头**：口型描述仍严禁夸张大嘴/吐舌，且**严禁塞入** `upper teeth visible / nasolabial / cheek tension / mouth interior` 等近景微解剖长句，**严禁在静态宽景里虚构 `push-in / zoom in / close-up`**（必须过 `validate_h3_prompts.py --wide-shot`）；若服装挂 `:prompt`，`detailed_description` 正文必须明写核心服装件（如腰带/袖饰）防丢衣。
4. **露肤与构图忠于原片（640×360 高清实查）**：服装参考图与原片露肤/姿势普查必须用 **640×360/格高清大图**（严禁只靠 320×180 缩略图）；原片露胸/露下体/无裙摆时严禁出现 `dress / skirt / hem`；0 人脸段正文禁写 `hair / braids / face / mouth / expression`。
5. **RTX 5070 Ti 16GB + 32GB RAM 硬规（`tela >= 0.6.2`）**：
   - 精度锁定 `--quant dit=nvfp4a8 --quant attn=fp8 --spark on`（LoRA 加 `:branch`）；
   - 多窗锁定 `--window-frames 107 --window-overlap 22 --window-blend warmup:4:5`（4 步 LoRA 改 `warmup:2:5`；大特写禁用 `average`）；
   - **连续长镜头无缝接力铁律（6 步 LoRA 黄金边界）**：同一连续镜头相邻段按 **`5 帧`重叠**（`5+17×0`，步长 `272f`）切片，每段加 `--decode=off -o seg_k.safetensors`，后续段加 **`--extend seg_{k-1}.safetensors:5:no-audio`**（**不传 `--prefix-noise-aug`**，且**单链严控 `≤ 4 段` / 约 `30–45 秒`**——实测 6 步蒸馏 LoRA 连链 `≥ 6` 段加 `prefix-noise-aug 0.08` 必爆发高频噪点雪崩导致腿部黑斑/背景雪花！），最后用 **`tela decode seg1.safetensors seg2.safetensors:overlap=5 ... -o clip.mp4`** 一次无损解码；超长视频直接按 30–45s 拆多条独立高光短链，链间用硬切或 0.4s 黑场淡入淡出，绝不硬连 10–25 段；皮肤词统一用 `natural matte smooth human skin`（宽景慎写 `pores`，防把高频噪点渲染成腿部黑斑）；
   - 内存预算：277f 链式段优先 `--ram-budget 18gb`（379f 用 `20gb`，`tela decode` 用 `20gb`），`--facefix` 小窗用 `--vram-budget 10gb --ram-budget 8gb`，必挂 `--spill-dir C:\tela_spill --preload-codecs off`；
   - `tela` 与 Python GPU 体检严格串行独占显存，严禁并发。
