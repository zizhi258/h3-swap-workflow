# Krea2 QuadView 参考图资产提示词模板库

> 所有英文模板直接粘进 ComfyUI 工作流 `krea2_identity_edit` 的 **节点 24**；**节点 22 negative 留空**；画幅默认 `1536×1024` 横板。

---

## 1. 三视图 / 多角度参考图（左 40% 正脸特写 + 正面全身 + 侧面全身）

### 【保留原服装版】

```text
Convert the character in the image into a photorealistic character sheet showing exactly three views arranged horizontally from left to right: a large detailed frontal face close-up occupying the left 40% of the canvas, a front full-body view, and a side full-body view. Keep the character's complete original outfit and accessories exactly as in the reference image: [OUTFIT — 逐项写：上衣/裙/裤/袜/鞋/手套/项链/耳饰等，款式、颜色、材质]. Keep the hair and head ornaments exactly as in the reference image: [HAIR & HEAD ORNAMENTS — 逐项写：发色、刘海、双马尾/麻花辫/盘发、发带/发饰、痣/耳饰等]. Maintain identical adult facial identity, eye makeup, hairstyle, head ornaments, outfit and body proportions across all views; the face close-up must match the reference face precisely. Clean plain white background, even soft studio lighting, both full-body views fully visible from head to toe, relaxed natural standing pose with arms down at her sides, natural skin texture, realistic skin detail, sharp focus, no text, no labels, no watermark.
```

### 【裸体版】

```text
Convert the character in the image into a photorealistic nude character sheet of an adult woman, showing exactly three views arranged horizontally from left to right: a large detailed frontal face close-up occupying the left 40% of the canvas, a front full-body view, and a side full-body view. She is completely nude with no clothing at all: bare shoulders, bare chest with fully exposed breasts and pink nipples, bare waist, bare hips, bare legs and bare feet; no top, no bra, no shirt, no skirt, no underwear, no stockings, no fabric, nothing covering or wrapping the body. Her pubic area is completely hairless and smooth: a bare, freshly shaved vulva with no pubic hair and no stubble, the whole pubic region clean and clearly visible. Keep her hair and head ornaments exactly as in the reference image: [HAIR & HEAD ORNAMENTS]. Maintain identical adult facial identity, eye makeup, hairstyle, head ornaments, and body proportions across all views; the face close-up must match the reference face precisely. Clean plain white background, even soft studio lighting, both full-body views fully visible from head to toe, relaxed natural standing pose with arms down at her sides, natural skin texture, realistic skin detail, sharp focus, no text, no labels, no watermark.
```

### 布局变体
- **标准正/侧/背三视图（无脸部特写）**：开头改为 `...showing exactly three views arranged horizontally from left to right: a front full-body view, a side full-body view, and a back full-body view.`，删去 `a large detailed frontal face close-up occupying the left 40% of the canvas,`。
- **四视图**：`...showing exactly four views arranged horizontally from left to right: a front full-body view, a three-quarter view, a side full-body view, and a back full-body view.`
- **脸部占比微调**：把 `occupying the left 40% of the canvas` 改为 `35%–45%` 或 `left 1/3`。

---

## 2. 单张正脸大特写（非三视图）

用途：生成单张正对镜头大特写（头顶到胸口/锁骨），作为 Tela 主脸参考（`--ref face.png:0.92mp`）。

### 【正脸·保留原服装版】

```text
Convert the character in the reference image into a photorealistic close-up frontal portrait of an adult woman, facing the camera straight on: head, neck, shoulders and upper chest framed from the top of her head to mid-chest, her face centered and large, eyes looking directly into the camera with a neutral soft expression. Keep her facial identity and features exactly as in the reference image: [FACE — 脸型、眼睛、眼妆、眉形、鼻子、嘴唇、肤色、痣等]. Keep her hairstyle and head ornaments exactly as in the reference image: [HAIR & HEAD ORNAMENTS]. Keep her complete original outfit and accessories visible on her shoulders and chest exactly as in the reference image: [OUTFIT]. Symmetrical frontal angle, clean plain white background, even soft studio lighting, natural skin texture, realistic skin detail, sharp focus, no text, no labels, no watermark.
```

### 【正脸·裸体版】

```text
Convert the character in the reference image into a photorealistic close-up frontal portrait of a nude adult woman, facing the camera straight on: head, neck, shoulders and bare upper chest framed from the top of her head to below the collarbone, her face centered and large, eyes looking directly into the camera with a neutral soft expression. She is completely nude with no clothing at all: bare shoulders, bare upper chest with fully exposed breasts and pink nipples visible at the bottom of the frame; no top, no bra, no shirt, no fabric, nothing covering or wrapping her body. Keep her facial identity and features exactly as in the reference image: [FACE]. Keep her hairstyle and head ornaments exactly as in the reference image: [HAIR & HEAD ORNAMENTS]. Symmetrical frontal angle, clean plain white background, even soft studio lighting, natural skin texture, realistic skin detail, sharp focus, no text, no labels, no watermark.
```

---

## 3. 遮脸人台服装资产视图（正常服饰版 / 色色半脱版）

### 模板 1｜正常服饰版 · 两视图（正面+侧面）

```text
Convert the character in the reference image into a clean costume reference sheet showing exactly TWO full-body figures standing side by side on a plain white background, with no other figures: the LEFT figure is a full-body FRONT view facing the camera straight on, and the RIGHT figure is a full-body SIDE view in profile, the body turned 90 degrees so that only her side is visible, her face and nose pointing to the left edge of the frame. Do not repeat the front view, do not draw a second front-view figure, do not add a third figure. Both figures stand in a calm neutral pose with arms slightly away from the body. In BOTH figures the head is a smooth, blank, featureless white store-display mannequin head with no eyes, no nose, no mouth, no lips, no facial features and no face skin at all; in the side view the head is still a smooth blank white profile with no protruding nose, lips or chin; there is no face anywhere in the image. Keep the hair and head accessories exactly as in the reference image on the mannequin heads: [HAIR & HEAD ORNAMENTS]. Keep the complete outfit and accessories exactly as in the reference image: [OUTFIT — 逐项列]. Both views must show the complete outfit from head to toe, with every garment piece, color, trim and accessory identical to the reference image. Symmetrical studio lighting, realistic fabric detail, sharp focus, clean white background with no people, no crowd, no text, no subtitles, no labels, no watermark.
```

### 模板 2｜正常服饰版 · 三视图（正/背/侧）

```text
Convert the character in the reference image into a clean costume reference sheet showing exactly THREE full-body figures standing side by side in a row on a plain white background: the LEFT figure is a full-body FRONT view facing the camera straight on, the CENTER figure is a full-body BACK view facing away from the camera, and the RIGHT figure is a full-body SIDE view in profile turned 90 degrees, her nose pointing to the left edge of the frame; no other figures, no fourth figure. All three figures stand in the same relaxed neutral pose with arms slightly away from the body. In EVERY figure the head is a smooth, blank, featureless white store-display mannequin head with no eyes, no nose, no mouth, no lips, no facial features and no face skin at all: the front view shows a completely blank white oval face, the back view shows the back of the head, and the side view shows a smooth blank white rounded oval seen from the side with NO nose, NO lips, NO chin, NO eye, NO eyebrow, NO eyelashes and NO facial contour protruding from it; there is no face anywhere in the image. Keep the hair and head accessories exactly as in the reference image on all three mannequin heads: [HAIR & HEAD ORNAMENTS]. Keep the complete outfit and accessories exactly as in the reference image on all three figures: [OUTFIT — 逐项列]. All three views show the complete outfit from head to toe, with every garment piece, color, trim and accessory identical to the reference image. Clean plain white background, even soft studio lighting, realistic fabric detail, sharp focus, no people, no crowd, no text, no subtitles, no labels, no watermark.
```

### 模板 3｜色色半脱版 · 两视图（正面+侧面）

```text
Convert the character in the reference image into a clean, provocative costume reference sheet showing exactly TWO full-body figures standing side by side on a plain white background: the LEFT figure is a full-body FRONT view facing the camera straight on with her legs slightly apart, and the RIGHT figure is a full-body SIDE view in profile turned 90 degrees, her nose pointing to the left edge of the frame; no other figures, no third figure, no duplicate front view. In BOTH figures the head is a smooth, blank, featureless white store-display mannequin head with no eyes, no nose, no mouth, no lips, no facial features and no face skin at all — a completely blank white oval in the front view and a smooth blank white rounded oval seen from the side with NO nose, NO lips, NO chin, NO eye, NO eyebrow, NO eyelashes and NO facial contour protruding from it; no facial features appear in profile either. The figure has an adult woman's body with pale skin. The outfit is worn in a deliberate state of seductive disarray, half slipped off: keep the complete outfit from the reference image — [OUTFIT — 逐项列] — but loosen it: the front of the bodice is unlaced and pulled down under her breasts, both natural firm bare breasts fully exposed with realistic matte skin texture and natural pale-pink nipples; one sleeve has slipped off her shoulder; one hand lifts the front of the skirt up to her waist; she wears NO panties — panties are completely removed, so her lower body is bare under the lifted skirt and her vulva is fully exposed and clearly visible; her pubic area is completely hairless and smooth, a bare, freshly shaved vulva with no pubic hair and no stubble; stockings, garters and shoes stay on. Keep the hair and head accessories exactly as in the reference image on the mannequin heads: [HAIR & HEAD ORNAMENTS]. Both views show the full body from head to toe; the side view clearly shows the profile of the loosened bodice with her bare chest and the lifted skirt. Symmetrical studio lighting, realistic fabric and skin detail, sharp focus, clean plain white background, no people, no text, no labels, no watermark.
```

### 模板 4｜色色半脱版 · 三视图补充句（推荐改用模板 5+6 拆单张更稳）

在模板 3 基础上改为 3 figures（LEFT front / CENTER back / RIGHT side），追加背面超短裙露臀缝句：
```text
the back of the bodice is laced loose and open, her bare back showing; in the BACK view the back of the skirt is hitched up high to her waist so the skirt becomes a super-short mini skirt, the back hem raised to the waist to fully expose her bare buttocks and the full butt crack (anal cleft) from behind, the ruffles bunched at her waist;
```

### 模板 5｜色色版 · 正面单张（推荐，防多画人）

```text
Convert the character in the reference image into a single full-body FRONT view of the costume only, facing the camera straight on, standing with her legs slightly apart on a plain white background. This single figure has a smooth, blank, featureless white store-display mannequin head with no eyes, no nose, no mouth, no lips, no facial features and no face skin at all; the face is a completely blank white oval. This figure has an adult woman's body with pale skin. Keep the hair and head accessories exactly as in the reference image on the mannequin head: [HAIR & HEAD ORNAMENTS]. The outfit is worn in a deliberate state of seductive disarray, half slipped off: keep the complete outfit from the reference image — [OUTFIT] — but loosen it: the front of the bodice is unlaced and pulled down under her breasts, both natural firm bare breasts fully exposed with realistic matte skin texture and natural pale-pink nipples; one sleeve has slipped off her shoulder; one hand lifts the front of the skirt up to her waist, the front hem becoming a very short mini skirt; she wears NO panties — panties are completely removed, so her lower body is bare under the lifted skirt and her vulva is fully exposed and clearly visible; her pubic area is completely hairless and smooth, a bare, freshly shaved vulva with no pubic hair and no stubble; stockings, garters and shoes stay on. Clean plain white background, even soft studio lighting, the complete figure visible from head to toe, single figure only, no other figures, no people, no crowd, no text, no subtitles, no labels, no watermark, realistic fabric and skin detail, sharp focus.
```

### 模板 6｜色色版 · 背面单张（推荐，与模板 5 横拼）

```text
Convert the character in the reference image into a single full-body BACK view of the costume only, standing with her back turned fully to the camera and her body facing away, on a plain white background. This single figure has a smooth, blank, featureless white store-display mannequin head seen from behind — only the back of the head is visible, no part of her face is visible at all. This figure has an adult woman's body with pale skin. Keep the hair and head accessories exactly as in the reference image seen from behind: [HAIR & HEAD ORNAMENTS] falling down her back. The outfit is worn in a deliberate state of seductive disarray, half slipped off: keep the complete outfit from the reference image — [OUTFIT] — but loosen it: the back of the bodice is laced loose and open, exposing her bare back from the shoulder blades to the waist; one sleeve has slipped off her shoulder; the back of the skirt is hitched up high to her waist so the skirt becomes a super-short mini skirt, the back hem raised to her waist with the ruffles bunched at her waist, fully exposing her bare buttocks and the full butt crack (anal cleft) from behind; she wears NO panties — panties are completely removed, so her bare buttocks and the butt crack are fully visible; stockings, garters and shoes stay on. Clean plain white background, even soft studio lighting, the complete figure visible from head to toe, single figure only, no other figures, no people, no crowd, no text, no subtitles, no labels, no watermark, realistic fabric and skin detail, sharp focus.
```

### 常用变体替换句
- **内裤拨到一边**：`she wears the panties but the crotch is pulled aside to one side, the thin fabric pushed sideways and held aside, fully exposing her vulva;`
- **裸体 + 保留配饰**：`Keep her [HAIR & HEAD ORNAMENTS], [配饰/白丝/鞋]; remove the dress, skirt, sleeves and panties — she is otherwise completely nude, and her pubic area is completely hairless and smooth.`

### 常见失败 → 处置表

| 现象 | 原因 | 处置 |
|---|---|---|
| 多出重复正面或中间多出真人脸 | QuadView LoRA 多人先验压过 `exactly N` | 裁左正+右侧直接用，或改模板 5+6 单张各跑再横拼 |
| 侧面仍露真人五官 | 侧面缺防凸起五官句 | 必须补 `seen from the side with NO nose, NO lips, NO chin, NO eye, NO eyebrow, NO eyelashes and NO facial contour protruding` |
| 背面裙摆过长未露臀 | 缺腰际超短裙句 | 必须补 `back hem raised to her waist, super-short mini skirt, ruffles bunched at her waist, fully expose bare buttocks and full butt crack (anal cleft)` |
| 裸胸发亮像硅胶/塑料球 | `IntoRealismV6` + `QuadView LoRA=1.0` + `pushed up` 易出棚拍塑料高光 | 用 `run_comfyui_krea2.py refine-chest --denoise 0.55`（C2 配方：`FinePorn_V7 + AsianAdultNSFW + Verite + seedra_skin`）局部 11 秒无损重修；模板中避免 `pushed up` |
| 内裤残留 / 阴部有毛 | 描写偏弱 | 显式写 `NO panties — completely removed` + `freshly shaved vulva, no pubic hair and no stubble` |

---

## 4. 自动裁切与横拼脚本（推荐使用内置 Python CLI）

### 4.1 推荐：使用内置 `run_comfyui_krea2.py`（全中文路径安全 + 最小通道 RGB 白带精裁 + 自动去残影紧凑横拼）
```powershell
# 1536x1024 三视图最小通道 RGB 白带精裁：默认只出 1024x1024 face_closeup.png（自动兼容 3/4 栏，异常可用 --manual-cuts "540,862,1188"）
& 'C:\project\minimax-h3-tela-swap\.venv\Scripts\python.exe' `
  '%USERPROFILE%\.gemini\config\skills\h3-ref-asset-prompts\scripts\run_comfyui_krea2.py' crop-3view `
  --input '<krea2_3view.png>' --out-dir '<out_dir>'

# 2~3 张单人白底图：自动丢弃边缘多余白模残影 + 紧裁白边紧凑横拼（默认 height=1024, gap=16，Tela 有效像素高度 +28%；如需固定画布加 --fixed-canvas --width 1536）
& 'C:\project\minimax-h3-tela-swap\.venv\Scripts\python.exe' `
  '%USERPROFILE%\.gemini\config\skills\h3-ref-asset-prompts\scripts\run_comfyui_krea2.py' stitch-h `
  --inputs '<front.png>' '<back.png>' --out '<stitched_compact.png>' --height 1024 --gap 16
```

### 4.2 手工 FFmpeg 快速固定裁切备选
```powershell
ffmpeg -y -v error -i "<krea2_identity_edit.png>" -vf "crop=720:720:30:70"   -frames:v 1 face_closeup.png
ffmpeg -y -v error -i "<krea2_identity_edit.png>" -vf "crop=360:1000:760:10" -frames:v 1 front.png
ffmpeg -y -v error -i "<krea2_identity_edit.png>" -vf "crop=400:1000:1136:10" -frames:v 1 side.png
```
