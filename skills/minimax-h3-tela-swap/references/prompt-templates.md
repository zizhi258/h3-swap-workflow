# MiniMax-H3 (`tela`) 六段式提示词模板集（v2.2 无损一镜接力 + 去伪人自然口型 + 景别分层版）

> 通用红线：
> 1. 全英文、UTF-8 无 BOM、无 Markdown 围栏、每窗严格 **`2,000–2,520` 字符**、每窗 `[Shot 1]`、跨窗用 `\n ||\n` 分隔。
> 2. **零否定词**（`no/not/never/without/avoid/forbid/do not/don't/cannot/prevent/zero/unwanted/revert/bleed/mix/swap/blur/distort/flicker/drift/artifact/hallucinate`）、**零过曝妆容词**（统一 `soft natural lips, natural fair skin`）、**零伪人大嘴词**（严禁 `wide open / mouth wide / gaping / tongue out / tongue showing / tongue lifting / lips wide apart / jaw dropped`）、**零原演员词**、**零 `toy/prop`**、**零 `(S1)`/`<d>`**、**零全局帧号 `Fxxxx-Fxxxx`**。
> 3. **去伪人口型 + 景别分层 + 防虚构推镜（v2.2）**：`<Subject 1>:` 与 `<Video 1>:` 均必须包含 `attribute_transfer`；**宽景/中全景及 `--extend` 连续镜头**口型严格控制在 **10–15 词以内**（`softly parted lips, natural petite mouth opening, relaxed lip corners`），严禁写入 `upper teeth visible / nasolabial / cheek tension / mouth interior` 近景微解剖词，且**静态宽景严禁出现 `push-in / zoom in / dolly in / close-up`**（防 `--extend` 多段滚雪球放大成特写，统一写 `steady wide full-body framing` 并过 `validate_h3_prompts.py --wide-shot`）；仅**中近景/大特写**补充颊颌联动与上齿微影。
> 4. **服装 `:prompt` 正文复现**：当服装图挂 `:prompt` 且原片裸露时，`detailed_description` 正文必须明写核心服装件（如腰带/袖口/袜边），防紧贴裸体原片导致服装消失。
> 5. **男主原貌行**：若有男主身体入画，独立一行 `The male partner's body: fully_preserved - ... kept as living anatomy in <Video 1>.`（句末写 `in <Video 1>.` 勿加冒号，避免与 `<Video 1>:` 行正则冲突）。

---

## 模板 1：单人露脸 + 去伪人自然口型 + 换装段（黄金结构 v2.1）

适用于：`--ref char_face:0.92mp --ref outfit:0.45mp`（或露下体段 `:0.65mp:prompt`）`--ref guide:0.40mp --audio forced`

```text
subject_definitions:
<Subject 1> is the adult woman from <Picture 1> and <Picture 2>: [FACE — oval East Asian face, large dark-brown eyes, natural fair skin, soft natural pale-pink lips, tiny beauty marks...]; [HAIR & HEADWEAR — jet-black hair, bangs, hair clip, earrings...], [OUTFIT — 只按真实版型写，露胸/无裙摆段严禁写 dress/skirt/hem; 若穿白丝须写 white sheer lace thigh-high stockings with lace cuffs and small red bows on <Subject 1>'s own two legs]; authentic matte human skin texture with subtle natural pores in matching dim warm indoor lighting. <Audio 1> is the synchronized original audio of <Video 1>.

summary:
[video editing + audio reuse] [一句话准确写出当前窗的真实姿势、躯干左/右倾与腿姿、景别、核心服装件与 softly parted lips 节拍]; about 4.5 seconds.

retention_analysis:
<Subject 1>: fully_preserved - face and identity from <Picture 1>; [HAIR, HEADWEAR, OUTFIT & STOCKINGS ON <Subject 1>'s OWN TWO LEGS] from <Picture 2>; natural proportional mouth parting, live facial expressions, eyebrows, eye gaze, blinking, breathing, torso posture and hand movements attribute_transfer from <Video 1>.
The male partner's body: fully_preserved - [仅写当前窗真实可见部位：bare hand and forearm / short-black-haired man behind her shoulder / bare thighs / bare erect penis and glans at bottom centre], kept as living anatomy in <Video 1>.
<Video 1>: attribute_transfer - exact camera height, [真实推拉/升降/躯干左倾或右倾/腿姿变化], framing, body posture, hand timing, live facial expressions and lip sync, warm dim room light, handheld motion.
<Audio 1>: partially_copy - the original sound.

detailed_description:
[Shot 1] Handheld first-person shot, camera height, framing and lighting as in <Video 1>. [按当前窗时间线精准描写：1) 真实体位、躯干左右倾斜与腿姿（如 thighs splayed wide flat / torso leaning camera-left）；2) 口型按景别分层——【宽景/中全景】仅写 10–15 词：softly parted lips with a natural petite mouth opening, relaxed lip corners, moving in sync with <Video 1> and <Audio 1>（禁写 teeth/nasolabial/cheek tension）；【中近景/大特写】可补充 gentle jaw lowering, subtle cheek tension and dim shaded mouth interior with faint natural upper teeth；3) 露肤严格按原片——露胸段写 bare breasts, areolae and nipples uncovered above [核心服装件如 white satin obi sash and slipped-off kimono sleeves]，露下体段写 bare pubic mound and vulva open and uncovered；4) 若窗内中途头出画，正向写 her head and face rise fully above the top edge]. Scene, lighting, framing and camera movement stay as in the original. Authentic matte human skin texture.

overall_soundscape:
The original audio of <Audio 1>: her voice, breathing and natural ambient sound, at original timing.

non_diegetic_music:
N/A; <Audio 1> at original timing.
```

---

## 模板 2：全程 0 人脸纯下身/近景段（防凭空塞脸 + 防遮裆 + 防串色）

适用于：`--ref char_face:0.92mp:prompt --ref outfit:0.65mp:prompt --ref guide:0.40mp`（或顽固段单窗 `outfit:0.45mp + guide:0.75mp`）

**关键区别**：
- `detailed_description` 中**严禁出现 `hair / braids / face / mouth / expression`** 等一切引出头部的词；
- 用纯正向句锁定无头构图：`The top edge cuts across her lower ribs, so her chest, shoulders, neck and head stay above the top edge throughout the window.`；
- 全文**严禁出现 `dress / skirt / hem`**，仅在腰际有衣边入画时写 `gathered red velvet white-lace band at the top edge`；
- `<Subject 1>:` 行改为 `live hip rhythm, breathing, posture and hand movements attribute_transfer from <Video 1>`。

---

## 模板 3：双人同框换人（一低头 + 一正脸）

适用于：`<Picture 1/2>` = 左人正脸 `:0.92mp` + 造型 `:0.65mp`，`<Picture 3/4>` = 右人正脸 `:0.92mp` + 造型 `:0.65mp`，`<Video 1>` = `guide:0.40mp`。

- 每个 `||` 窗口同时保留 `<Subject 1>` 与 `<Subject 2>` 定义，并用空间位置 + 动作双锚定（`on the left side ...` vs `on the right side ...`）；
- 两人的 `retention_analysis` 均带 `live facial expressions, dynamic mouth opening, gaze and lip sync attribute_transfer from <Video 1>`；
- 若 Pass 1 某人低头仍 `< 0.38`，Pass 2 用**互扣对方脸框**的黑白遮罩单独挂该人 1 张正脸跑 `--facefix`，彻底零串脸。

---

## 模板 4：`--facefix` 局部人脸精修短 Prompt（1–2 句）

适用于 `--canvas <73f.mp4> --mask <oval_mask.mp4>:grow=0 --facefix --denoise 0.65 --ref <char_face>:0.92mp`：

```text
Sharp natural face matching <Picture 1>: large dark-brown eyes with double eyelids and long lashes, slim straight nasal bridge, full soft natural lips, natural fair matte skin texture, [identity marks such as beauty marks], keeping the exact live facial expression, eye gaze, blinking, and natural proportional soft lip parting of the frame, blending seamlessly into the surrounding hair, headwear and room light.
```
