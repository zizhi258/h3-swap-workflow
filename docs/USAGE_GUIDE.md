# MiniMax-H3 视频换脸与参考图资产 Skill 使用说明（v2.4）

> 适用环境：本机 RTX 5070 Ti 16GB + 32GB RAM · `sfumato-ai/tela v0.6.2+ (cu134)` · 本地 DSH (`deepseek-v4.1-flash High`) · ComfyUI `krea2_identity_edit` + `TelaContactSheet`
> 最后整理日期：2027-01-01（SOP 定稿 **v2.4** · 无损潜空间一镜到底 + 同人种活表情不木头人 + 横躺 90° 旋正 `736×1312` 破死角 + 精华高光模式）
> GitHub 一体化仓库：https://github.com/zizhi258/h3-swap-workflow （本地目录：`C:\project\h3-swap-workflow`）

---

## 一、三大活跃 Skill 一览（已统一同步至 `.gemini`、`.dsh` 与 GitHub 仓库）

| Skill 名称 | 负责的事情 | 主文件位置 |
|---|---|---|
| **`h3-ref-asset-prompts`** | **视频/图片 → 一键全自动生成参考图资产**：自动抽帧挑最佳正脸/服装帧 → 聚焦裁切放大参考脸（色色版切至下巴绝衣领）→ DSH 写 Krea2 提示词 → **操控本机 ComfyUI (`127.0.0.1:8188`) 自动生图** + C2 胸部去塑料写实精修 + **最小通道 RGB 白带精裁** + **去残影紧凑横拼**（Tela 有效主体高度直接 **+28%**） | `%USERPROFILE%\.gemini\config\skills\h3-ref-asset-prompts\SKILL.md`<br>`...\workflows\krea2_quadview_api.json`<br>`...\scripts\` |
| **`minimax-h3-tela-swap`**（**v2.4**） | **唯一 H3 视频换脸/换装全流程生产主规范**：<br>① `tela v0.6.2+` 无损潜空间 `--decode=off` + `--extend:5:no-audio`（6 步 LoRA 单链严控 `≤ 4` 段/30–45s、**不传 `--prefix-noise-aug`**、禁 `pores` 防腿部黑斑）+ `tela decode` 一镜到底；<br>② **v2.3 同人种活表情黄金配方**：删 `large dark brown eyes` 与死板 `relaxed lip corners`、逐窗照高清图实写闭眼/皱眉/仰头/微笑 + 正文显式锚定 `<Subject 1> from <Picture 1>` + **同人种活表情段用 `guide:0.30mp`**；<br>③ **v2.4 横躺大旋转角（60°–90°）破局法**：FFmpeg `transpose=1/2` 旋正至 `736×1312` 竖屏换脸后再旋回 `1312×736`；<br>④ 像素差切镜检测 + `flow >= 0.30` 运动轨迹门禁、分段 `:prompt` 防遮裆防红染、GPU 三合一客观体检与 `--facefix` 精修 | `%USERPROFILE%\.gemini\config\skills\minimax-h3-tela-swap\SKILL.md`<br>`...\references\production-sop-5070ti.md`<br>`...\scripts\` |
| **`dsh-operations`** | 本地 DSH 并发监督（`dsh-supervisor.mjs`，内置 `--max-steps 50` 熔断）、`640×360` 高清看图核查红线、推理档位分层（`effort-low`）与双轨溢出兜底 | `%USERPROFILE%\.gemini\config\skills\dsh-operations\SKILL.md` |

---

## 二、场景 1：生成人物/服装参考图资产（自动命中 `h3-ref-asset-prompts`）

> 提前打开本机 ComfyUI（`http://127.0.0.1:8188`），Agent 即可全自动抽帧 → 选帧 → DSH 写词 → 操控 ComfyUI 出图 → C2 写实精修 → 视觉复检 → 裁切/横拼交付。

### 1. 给视频，一键自动生成「人物资产」（正常版 / 色色版）
```text
按 h3-ref-asset-prompts，根据这个视频自动抽最佳帧并用我本机 ComfyUI 生成人物资产（正常版 + 色色版，跑原生 1536×1024 只裁出高像度正脸特写，不导出全身小脸）：
- 视频路径：%USERPROFILE%\Desktop\...\目标视频.mp4
- 保存目录：%USERPROFILE%\Desktop\新建文件夹\新角色资产
```

### 2. 给视频，一键自动生成「服装资产」（正常版 / 色色版，遮脸白人台）
```text
按 h3-ref-asset-prompts，根据这个视频自动抽最佳服装帧并用我本机 ComfyUI 生成遮脸人台服装资产（正常版 + 色色版，色色版拆正面+背面单张、跑 C2 胸部写实精修后自动去残影紧凑横拼）：
- 视频路径：%USERPROFILE%\Desktop\...\目标视频.mp4
- 保存目录：%USERPROFILE%\Desktop\新建文件夹\服装资产\新服装
```

### 3. 给视频或图片，一次性出齐整套资产（人物正常/色色 + 服装正常/色色）
```text
按 h3-ref-asset-prompts，根据以下素材并用本机 ComfyUI 生成整套资产（人物资产正常版+色色版、服装资产正常版+色色版）：
- 素材路径：%USERPROFILE%\Desktop\...\视频或图片路径
- 保存目录：%USERPROFILE%\Desktop\新建文件夹\整套资产
```

---

## 三、场景 2：跑视频换脸 / 换装全流程（自动命中 `minimax-h3-tela-swap` v2.4 + `dsh-operations`）

新开对话直接按你的视频长度复制下面对应模板发给 Agent，无需再重复解释参数与踩坑细节：

### 1. 超长视频「精华片段模式 · AI 2 分钟初筛点菜」（10–120 分钟长片强烈推荐）
```text
按 minimax-h3-tela-swap SOP v2.4「精华片段模式」处理这条长视频，先不要整片渲染：
- 目标长视频：<VIDEO_DIR>\...\长视频.mp4
- 人物原图：%USERPROFILE%\Desktop\新建文件夹\...\人物资产_色色版_正脸特写.png
- 人物服装：%USERPROFILE%\Desktop\新建文件夹\...\服装资产_色色版_正背拼接.png（注明：保留白丝 / 裸腿 / 或“纯换脸保留原片服装”）
- 目标总时长：约 3–6 分钟精华
- 露肤与表情原则：露肤忠于原片；按 v2.4 活表情规范逐窗实写闭眼/皱眉/微笑/仰头等真实神态（禁写 large dark brown eyes / relaxed lip corners / pores / 夸张大嘴词），正文每窗显式锚定 <Subject 1> from <Picture 1>；同人种默认 guide:0.30mp 防串原脸（跨人种 0.40mp）
- 大角度与运动门禁：像素差切镜检测，同房间切镜自动断开 --extend；横躺 60°–90° 镜头启用 v2.4 视频 90° 旋正（736×1312 竖屏换脸再旋回）；严格执行 flow >= 0.30 运动轨迹门禁防自造画面
- 第一步：先用本地 GPU 客观扫描全片，筛出正脸清晰、0 切镜、视角佳的 Top 20 候选高光，输出 640×360 高清预览图 + 时间码评分表给我挑选；
- 第二步：我勾选后，先跑 73 帧门禁确认，再按 v2.4 无损 --extend:5 短链（每段 3 子段 / 34.2s，不加 --prefix-noise-aug）逐段出片、淘汰不达标段，合成 0.35s 黑场过渡高标精华合集交付。
```

### 2. 短中片制作（≤ 5 分钟，v2.4 无损潜空间短链）
```text
按 minimax-h3-tela-swap SOP v2.4 与 dsh-operations 执行无损活表情换脸换装：
- 目标视频：%USERPROFILE%\Desktop\...\目标视频.mp4
- 人物原图：%USERPROFILE%\Desktop\新建文件夹\...\人物正脸.png
- 人物服装：%USERPROFILE%\Desktop\新建文件夹\...\服装资产.png（注明：保留白丝 / 裸腿 / 或“纯换脸保留原片服装”）
- 露肤与表情原则：原片露胸就露胸、下体与男主部位忠于原片；按 v2.4 逐窗实写真实眼神/闭眼/情绪 + 正文显式写 <Subject 1> from <Picture 1>，同人种 guide:0.30mp、跨人种 guide:0.40mp；横躺大角度镜头自动 90° 旋正至 736×1312 渲染再旋回
- 连续性要求：同镜头用 tela v0.6.2+ 无损 --extend:5 + tela decode（6 步 LoRA 单链严控 ≤4 段/30–45s、不传 --prefix-noise-aug 防腿部黑斑，超长镜头拆短链并以 0.35s 黑场过渡）
- 流程：先跑 Phase 2 的 73 帧样片给我确认，通过后再全量跑完并交付到视频同目录。
```

### 3. 指定时间段精华精做（你已看好时间段直接报点）
```text
按 minimax-h3-tela-swap SOP v2.4 与 dsh-operations，只换下面指定精华片段并交付到视频同目录：
- 目标视频：<VIDEO_DIR>\...\长视频.mp4
- 指定片段：08:12–08:46、21:30–22:04、45:10–45:44（自动贴切镜与 17k+5 网格；横躺镜头自动 90° 旋正 736×1312 渲染再旋回）
- 人物原图：%USERPROFILE%\Desktop\新建文件夹\...\人物正脸.png
- 人物服装：%USERPROFILE%\Desktop\新建文件夹\...\服装资产.png（或“纯换脸”）
- 交付形式：每段各出独立成片 + 合成 0.35s 黑场过渡精华合集（先出 73 帧样片确认后再开跑）
```

---

## 四、局部返修快捷指令（不用重跑整片！）

观看成片后如果发现局部有问题，直接按对应情况发一句话即可：

- **表情发僵 / 像瞪眼木头人**：
  > 「`Cxx` 表情偏僵，按 v2.4 活表情规范删掉 `large dark brown eyes` 与 `relaxed lip corners`，对照 640×360 图逐窗实写闭眼/皱眉/仰头情绪，正文补 `<Subject 1> from <Picture 1>` 并用 `guide:0.30mp` 重跑该段。」
- **横躺/仰卧镜头脸没换上（直接穿透原演员）**：
  > 「`Cxx` 横躺角度太大穿透原脸，启用 v2.4 90° 旋正换脸法：FFmpeg `transpose=1`（或 `2`）把引导旋成 `736×1312` 竖屏使人脸正立，重写竖屏方位活表情词（正文带 `<Subject 1> from <Picture 1>`）以 `--size 736x1312` 渲染，出片后反向 `transpose` 旋回 `1312×736`。」
- **某段动作/房间和原片完全不像（无运动轨迹 / 跨切镜僵死）**：
  > 「`Cxx` 脱离原片运动轨迹（`flow < 0.30`），用像素差重新检测同房间硬切并在切镜处断开 `--extend`，把该段引导提到 `0.38–0.42mp` 重渲。」
- **腿部或暗部出现灰黑斑点 / 椒盐雪花**：
  > 「确认 `--extend:5` 单链不超过 4 段、已去掉 `--prefix-noise-aug`、且提示词删净 `pores` 改 `smooth natural matte human skin` 后重渲。」
- **段间出现闪烁/重影，或镜头越推越近**：
  > 「确认 `sXX` 已通过 `--wide-shot` 校验（无 `push-in` 与近景微解剖词），同镜头改用 `tela v0.6.2+` `--extend:5:no-audio` + `tela decode :overlap=5` 重跑。」
- **张嘴偏大 / 出现硅胶娃娃 O 型嘴或吐舌伪人感**：
  > 「`sXX` 张嘴偏夸张有伪人感，清掉夸张大嘴/吐舌词改 `softly parted lips, natural petite mouth opening` 后重渲。」
- **某几秒脸不像 / 局部掉脸**：
  > 「`0:20–0:24` 脸像度低，用精确 `trim=start_frame:end_frame` 切片单独跑 `--facefix`（6 帧余弦羽化，仅 `gain >= +0.05` 才回填）。」
- **原片露胸/露下体被盖住，或底部出现亮红串色**：
  > 「删净 `dress/skirt/hem`，将该段服装图改 `:0.65mp:prompt`（正文保留核心腰带/袖饰锚定）重渲。」

---

## 五、日常维护与 GitHub 仓库双向同步

1. **单卡独占原则**：`tela` 渲染期间不要在同一台电脑同时跑 ComfyUI 大模型或额外 GPU 脚本，避免抢占 16GB 显存与 32GB 主机内存触发 headroom 报错。
2. **单一真源 + GitHub 持续更新**：
   - 本地改完 Skill 或工作流规范后，在 `C:\project\h3-swap-workflow` 一键回拉脱敏并推送 GitHub：
     ```powershell
     cd C:\project\h3-swap-workflow
     powershell -ExecutionPolicy Bypass -File .\scripts\sync-from-local.ps1
     git add -A; git commit -m "feat: update workflow"; git push
     ```
   - 换新电脑或恢复环境时，一键把仓库全部 3 大 Skill 安装到 `.gemini` 和 `.dsh`：
     ```powershell
     powershell -ExecutionPolicy Bypass -File .\scripts\install-skills.ps1
     ```
3. **DSH 额度优化与双轨兜底**：
   - 默认主配置保持 `high` 不动；粗选窗、常规复检、字面小修挂只读 `patches\effort-low.patch.yml` 省额度；建档/写词/排障及露肤/串色敏感段复检严格保持 `high`；
   - `dsh-supervisor.mjs` 内置 `--max-steps 50` 硬熔断防跑飞烧额度；撞配额上限时含图/敏感任务切 `fallback-deepseek-official.patch.yml`，纯文本改词切 `web/cordis.patch.yml + fallback-cpa-text.patch.yml`。
4. **内置可复用脚本**（`%USERPROFILE%\.gemini\config\skills\minimax-h3-tela-swap\scripts\`）：
   - `audit_clip_gpu.py`：GPU ArcFace 人脸像度与源脸泄漏审计
   - `audit_motion_framing.py`：P0 抗换装动作/光流/推拉运镜/多脸自检
   - `audit_mar_gpu.py`：106 点嘴部开合幅度（MAR）动态跟随体检
   - `validate_h3_prompts.py`：六段式提示词硬规自动校验器
