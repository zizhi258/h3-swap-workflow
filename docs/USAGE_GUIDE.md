# MiniMax-H3 视频换脸与参考图资产 Skill 使用说明（v3.0 · First-Pass-Right）

> 适用环境：本机 RTX 5070 Ti 16GB + 32GB RAM · `sfumato-ai/tela v0.6.2 (cu134)` · 本地 DSH (`deepseek-v4.1-flash High`) · ComfyUI `krea2_identity_edit`
> 最后整理日期：2027-01-01（SOP 定稿 **v3.0.0 · First-Pass-Right**：自动预检路由 → 结构化 `scene_spec.json` 编译 → 73 帧探针与 `refmod` 熔断 → 无损短链渲染与正立空间验收）
> GitHub 一体化仓库：https://github.com/zizhi258/h3-swap-workflow （本地目录：`C:\project\h3-swap-workflow`）

---

## 一、三大活跃 Skill 一览（已统一同步至 `.gemini`、`.dsh` 与 GitHub 仓库）

| Skill 名称 | 负责的事情 | 主文件位置 |
|---|---|---|
| **`minimax-h3-tela-swap`**（**v3.0.0**） | **First-Pass-Right 视频换脸/换装全流程主套件**：<br>① `preflight_router.py`：逐帧 HSV+像素 MAD 切镜、双眼倾角自动判 `cw90/ccw90` 旋正、EAR 闭眼/MAR/身份混淆风险自动分类与引导初值路由，生成 `preflight_manifest.json` 与渲染方向高清接触表；<br>② `compile_prompts.py` + `validate_h3_prompts.py`：DSH 只填结构化观察 `scene_spec.json`，确定性编译 `2050–2480` 字符六段式并自动强校验（禁静态表情套话、禁 `pores`、强校验正文 `<Picture 1>` 与 `outfit_core`）；<br>③ `run_pipeline.py`：支持 `--dry-run` 预演、`--mode probe`（`step2` 极速探针或 `full73`）、`--use-refmod` 单人角色烘焙抗泄漏、`aborted_at_s1` 熔断止损、单链 `≤ 4` 段无损 `--extend:5` + `tela decode --crf 0`、Pass 2 局部 `--facefix` 与正立空间三合一质检 | `%USERPROFILE%\.gemini\config\skills\minimax-h3-tela-swap\SKILL.md`<br>`...\references\production-sop-5070ti.md`<br>`...\references\cli-recipes.md`<br>`...\scripts\` |
| **`h3-ref-asset-prompts`** | **视频/图片 → 一键自动生成参考图资产**：CPU 抽帧初筛 → 聚焦裁切放大参考脸 → DSH 写 Krea2 提示词 → 操控本机 ComfyUI (`127.0.0.1:8188`) 出图 → C2 胸部写实精修 → 最小通道 RGB 白带精裁 → 去残影紧凑横拼 | `%USERPROFILE%\.gemini\config\skills\h3-ref-asset-prompts\SKILL.md`<br>`...\workflows\krea2_quadview_api.json`<br>`...\scripts\` |
| **`dsh-operations`** | 本地 DSH 并发监督（`dsh-supervisor.mjs`，`--max-steps 50` 熔断）、`640×360` 高清看图核查红线、推理档位分层与双轨溢出兜底 | `%USERPROFILE%\.gemini\config\skills\dsh-operations\SKILL.md` |

---

## 二、场景 1：生成人物/服装参考图资产（自动命中 `h3-ref-asset-prompts`）

> 提前启动本机 ComfyUI（`http://127.0.0.1:8188`），Agent 即可全自动抽帧 → 选帧 → DSH 写词 → 操控 ComfyUI 出图 → C2 写实精修 → 复检裁切交付。

### 1. 一键生成整套资产（人物正常/色色 + 服装正常/色色）
```text
按 h3-ref-asset-prompts，根据以下素材并用本机 ComfyUI 生成整套资产（人物资产正常版+色色版、服装资产正常版+色色版）：
- 素材路径：%USERPROFILE%\Desktop\...\视频或图片路径
- 保存目录：%USERPROFILE%\Desktop\新建文件夹\整套资产
```

### 2. 单独生成人物正脸特写 或 遮脸白人台服装资产
```text
按 h3-ref-asset-prompts，根据这个视频自动抽最佳帧并用本机 ComfyUI 生成【人物资产色色版正脸特写 / 遮脸人台服装资产色色版紧凑横拼】：
- 视频路径：%USERPROFILE%\Desktop\...\目标视频.mp4
- 保存目录：%USERPROFILE%\Desktop\新建文件夹\新资产
```

---

## 三、场景 2：跑视频换脸 / 换装全流程（自动命中 `minimax-h3-tela-swap` v3.0.0）

新开对话直接按你的素材类型复制下面对应模板发给 Agent，即可走完整的 **v3.0 First-Pass-Right 五步闭环**：

### 1. 超长视频「先筛高光 → 再走 v3.0 First-Pass-Right」（10–120 分钟长片推荐）
```text
按 minimax-h3-tela-swap v3.0（First-Pass-Right）与 dsh-operations 处理这条长视频：
- 目标长视频：<VIDEO_DIR>\...\长视频.mp4
- 人物原图（含留白，供 InsightFace）：%USERPROFILE%\Desktop\新建文件夹\...\原图.png
- 人物正脸（1024×1024 紧裁，供 Tela）：%USERPROFILE%\Desktop\新建文件夹\...\人物资产_色色版_正脸特写.png
- 人物服装：%USERPROFILE%\Desktop\新建文件夹\...\服装资产_色色版_正背拼接.png（或注明“纯换脸”）
- 目标总时长：约 3–6 分钟精华
- 执行要求：
  1. 先用本地 GPU 扫描全片筛出 Top 20 候选高清预览图 + 时间码给我点菜；
  2. 我选定片段后，严格按 v3.0 流程执行：preflight_router.py 预检路由（切镜/旋正/风险分类）→ DSH 只填结构化 scene_spec.json 并用 compile_prompts.py 编译校验 → run_pipeline.py --dry-run 核对计划 → --mode probe 跑 73 帧探针（需要时开启 --probe-all-clips / --use-refmod）→ 探针通过后再 --mode render 跑无损短链，最终按 pipeline_report.json 验收并交付通过项与合集（review / blocked_probe / aborted_at_* 绝不混入交付）。
```

### 2. 已切好的短片 / 多段合集目录（直接进 v3.0 预检 → 探针 → 渲染）
```text
按 minimax-h3-tela-swap v3.0（First-Pass-Right）与 dsh-operations 处理以下引导片：
- 输入目录/视频：C:\...\guides\
- 人物原图（留白建库）：%USERPROFILE%\Desktop\新建文件夹\...\原图.png
- 人物正脸（Tela 0.92mp）：%USERPROFILE%\Desktop\新建文件夹\...\人物正脸.png
- 人物服装：%USERPROFILE%\Desktop\新建文件夹\...\服装资产.png（或“纯换脸”）
- 执行要求：新建独立纯 ASCII 工作目录（原片与参考图只读）；按 v3.0 依次执行 preflight_router.py → DSH 填 scene_spec.json + compile_prompts.py 编译 → run_pipeline.py --dry-run → --mode probe（先给我看探针报告确认）→ --mode render 全量出片验收交付。
```

### 3. 单人顽固泄漏 / 差异较大多片组增强开关
- **多片机位或人物差异大**：在指令里加一句 `探针加 --probe-all-clips 每片首段单测`；
- **单人长镜头反复串原脸**：在指令里加一句 `开启 --use-refmod 角色烘焙抗身份泄漏`；
- **想用完整 6 步探针替代 2 步极速预览**：加一句 `探针用 --probe-mode full73`。

---

## 四、v3.0 异常状态速查与返修口令

查看运行目录下的 `pipeline_report.json`，遇到非通过状态直接按表处理，**严禁把 `review / blocked_probe / aborted_at_*` 当作通过交付**：

| 报告状态 / 现象 | 根因 | 一键处理口令 |
|---|---|---|
| **`high_risk_skip`** | 帧率不符、片段过短、极少检出或严重遮挡 | 「跳过该段，或人工重选更清晰起止点后重新 `preflight_router.py`。」 |
| **`blocked_probe`** | 探针缺失、过期或 73 帧探针未过门禁 | 「查看 `pipeline_report.json` 中该类探针的 `af / s_src / flow / zoom` 与预览视频，修正方向/切点/观察记录或开启 `--use-refmod` 后重跑 `--mode probe`。」 |
| **`aborted_at_s1` / `aborted_at_sN`** | 正式段调整 1 次后仍严重泄漏或 `flow < 0.20` 触发熔断止损 | 「检查对应段日志、原片是否存在未拆分的段内切镜或姿态翻转；按切点重拆片或改 `scene_spec.json` 重编译后再跑。」 |
| **`review`** | 最终运动审计失败、`ex7_peak` 接缝异常或帧数/门禁告警 | 「对照旋正空间审计 JSON 与原方向成片肉眼复核关键帧，确认是快速运动误报还是真实漂移/跳变，仅单修问题段。」 |
| **需要调整某窗表情或服装描写** | 观察记录不够精准（**禁止手改成品 `.txt` 或打正则补丁**） | 「修改 `scene_spec.json` 中对应窗的 `eye_expression / mouth_cue / outfit_core`，重新运行 `compile_prompts.py` 编译校验后再重跑该段。」 |

---

## 五、日常维护与 GitHub 仓库双向同步

1. **单卡独占原则**：所有 GPU 任务（`preflight_router.py`、`tela.exe`、GPU 体检）严格串行执行，渲染期间勿同时跑 ComfyUI 大模型。
2. **单一真源 + GitHub 持续更新**：
   - 本地修改 `.gemini\config\skills\` 后，一键同步 `.dsh\skills\` 并脱敏推送至 GitHub 仓库：
     ```powershell
     cd C:\project\h3-swap-workflow
     powershell -ExecutionPolicy Bypass -File .\scripts\sync-from-local.ps1
     git add -A; git commit -m "feat: update workflow"; git push
     ```
   - 换新电脑或从 GitHub 拉取最新版本后，一键安装全部 3 大 Skill 到本机：
     ```powershell
     powershell -ExecutionPolicy Bypass -File .\scripts\install-skills.ps1
     ```
3. **DSH 额度优化与熔断**：主配置保持 `high`；`dsh-supervisor.mjs` 内置 `--max-steps 50` 硬熔断；配额受限时按 `dsh-operations` 规范临时叠加只读 `effort-low.patch.yml` 或 `fallback-deepseek-official.patch.yml`。
