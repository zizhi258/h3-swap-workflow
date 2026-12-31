# h3-swap-workflow

[![Version](https://img.shields.io/badge/SOP-v3.0.0%20First--Pass--Right-blue.svg)](CHANGELOG.md)
[![Engine](https://img.shields.io/badge/tela-v0.6.2%2B-green.svg)](https://github.com/sfumato-ai/tela)
[![GPU](https://img.shields.io/badge/RTX%205070%20Ti-16GB%20Blackwell-76b900.svg)](#硬件与环境要求)
[![License](https://img.shields.io/badge/license-MIT-lightgrey.svg)](LICENSE)

一套面向 **Windows + RTX 5070 Ti 16GB（Blackwell `sm_120`）+ 32GB RAM** 实战打磨的 **MiniMax-H3（`sfumato-ai/tela`）全流程视频换脸 / 角色替换 / 参考图资产生产工程套件（SOP v3.0 · First-Pass-Right）**。

整合全部 **3 大 Agent Skills**、**ComfyUI Krea2 工作流**、**DSH 并发监督调度器**、**v3.0 预检路由 → 结构化提示词编译器 → 探针熔断编排器** 与 **GPU 三合一客观质检工具**，支持一键双向同步到本机 Agent 目录并持续迭代。

---

## v3.0 · First-Pass-Right 核心架构

> 先把机位、方向、切镜、景别和身份泄漏风险写入确定性清单，再用 73 帧探针验证通过后再分配长链渲染时间。

```mermaid
flowchart LR
    A["原始照片 / 长视频"] --> B["Skill 1: h3-ref-asset-prompts<br/>ComfyUI Krea2 自动抽帧出图<br/>白带精裁 + 紧凑横拼 + C2 写实精修"]
    A --> C["Step 1: preflight_router.py<br/>像素MAD+HSV切镜 · 双眼倾角旋正<br/>EAR闭眼/MAR/身份混淆风险分类<br/>输出 preflight_manifest.json + 接触表"]
    B --> D["Step 2: DSH + compile_prompts.py<br/>DSH 只填结构化 scene_spec.json<br/>确定性编译六段式提示词 + 硬校验"]
    C --> D
    D --> E["Step 3: run_pipeline.py --mode probe<br/>按风险类别 73f 快速探针 (step2/full73)<br/>单人泄漏支持 --use-refmod 烘焙<br/>失败即熔断 blocked_probe"]
    E --> F["Step 4: run_pipeline.py --mode render<br/>tela v0.6.2 无损 --extend:5 短链 (≤4段)<br/>首段熔断 aborted_at_s1 · CRF0解码<br/>Pass 2 局部 --facefix (增益≥+0.05)"]
    F --> G["Step 5: 正立空间三合一体检<br/>身份 + 运动构图 + 口型MAR + ex7接缝<br/>反向旋回 CRF16 成片 + pipeline_report.json"]
```

---

## 核心能力速览（v3.0）

| 模块 | 核心机制 | 解决的痛点 |
|---|---|---|
| **自动预检路由 (`preflight_router.py`)** | 逐帧 160×90 HSV + 像素 MAD 切镜、双眼连线测倾角自动判定 `cw90/ccw90`、EAR 闭眼比例 + MAR + `same_ethnicity_risk` 自动路由风险类别与引导初值（`0.40 / 0.30 / 0.36mp`） | 告别肉眼猜切镜、告别横躺 60°–90° 盲跑穿透原脸、提前跳过 `high_risk_skip` |
| **结构化编译器 (`compile_prompts.py`)** | DSH 只输出客观观察 JSON（`scene_spec.json`：`character_profile` 建档一次 + 每窗纯观察事实），编译器确定性生成 `2050–2480` 字符六段式并自动调用 `validate_h3_prompts.py` | 彻底消除手写提示词漏 `<Picture 1>` 锚点、丢 `:prompt` 衣件、字数超限、禁词与正则补丁 |
| **探针与熔断编排 (`run_pipeline.py`)** | 支持 `--dry-run` 预演、`--mode probe`（`step2` 极速预览或 `full73`）按风险类试跑、`--use-refmod` 角色烘焙抗泄漏、`aborted_at_s1` 首段失败立即停损 | 避免盲跑几小时才发现串脸或运动漂移；单链严控 `≤ 4` 段禁用前缀噪声增强根治黑斑 |
| **无损接力与正立质检** | 同组 `.safetensors` 统一 `tela decode --crf 0`（零像素叠化），在正立空间串行运行 ArcFace / 抗换装 Motion / 106 点 MAR / `ex7_peak` 接缝审计后再旋回 CRF 16 交付 | 消灭段间闪烁、消除横躺段审计误差、`pipeline_report.json` 原子落盘可断点续跑 |
| **参考资产自动化 (`h3-ref-asset-prompts`)** | CPU 抽帧初筛 → DSH 写 Krea2 词 → ComfyUI 出图 → C2 胸部写实精修 → 最小通道 RGB 白带精裁 → 去残影紧凑横拼 | 为 Tela `:0.92mp / :0.45mp` 吃满有效像素与身份像度 |

---

## 仓库目录结构

```text
h3-swap-workflow/
├── README.md                          # 本文件
├── CHANGELOG.md                       # v2.0 → v3.0 实战演进与架构重构记录
├── LICENSE                            # MIT License
├── docs/
│   └── USAGE_GUIDE.md                 # 开箱即用的 v3.0 对话指令模板 & 排障手册
├── skills/                            # 三大核心 Skill（单一真源）
│   ├── minimax-h3-tela-swap/          # ★ v3.0.0 First-Pass-Right 完整生产套件
│   │   ├── SKILL.md
│   │   ├── references/
│   │   │   ├── production-sop-5070ti.md  # 路由、门禁、断点与验收规范
│   │   │   ├── prompt-templates.md       # DSH scene_spec.json 契约与编译校验规则
│   │   │   └── cli-recipes.md            # Windows PowerShell 操作手册与 Tela 接口核对
│   │   └── scripts/
│   │       ├── preflight_router.py       # Step 1：切镜 / 方向旋正 / 风险分类 / 接触表
│   │       ├── compile_prompts.py        # Step 2：scene_spec.json → 六段式提示词编译器
│   │       ├── validate_h3_prompts.py    # 硬规校验器（含 --require-kw / 禁静态表情套话）
│   │       ├── run_pipeline.py           # Step 3–5：探针 / refmod / 短链渲染 / 熔断 / facefix 编排器
│   │       ├── audit_clip_gpu.py         # GPU ArcFace 身份审计
│   │       ├── audit_motion_framing.py   # 抗换装运动与景别审计
│   │       └── audit_mar_gpu.py          # 106 点嘴部开合 MAR 审计
│   ├── h3-ref-asset-prompts/          # Krea2 QuadView + ComfyUI 自动抽帧/出图/精修/裁切/横拼
│   └── dsh-operations/                # DSH 并发监督 (dsh-supervisor.mjs) + 推理分层/兜底 patch
├── pipelines/                         # 长视频全片高光初筛与独立批处理脚本（配套工具）
│   ├── README.md
│   ├── requirements.txt
│   ├── config.example.json
│   ├── scan_highlights.py             # NVDEC + GPU 全片扫脸/清晰度/切镜 -> Top-K 候选图
│   ├── prepare_highlights.py          # 821f (3×277f / 5f重叠) 切片 + 接触表
│   └── run_v23_highlights.py          # 独立轻量高光短链批跑脚本
└── scripts/                           # 本机 Skill 双向同步工具
    ├── install-skills.ps1             # 仓库 skills/ → ~/.gemini/config/skills & ~/.dsh/skills
    └── sync-from-local.ps1            # 本机 ~/.gemini/config/skills → 仓库 skills/（自动脱敏清缓存）
```

---

## 硬件与环境要求

- **GPU**：NVIDIA RTX 5070 Ti 16GB（Blackwell `sm_120`，CUDA 13.4）或同级别 ≥16GB 显存显卡
- **内存**：≥32GB 系统内存 + NVMe 固态盘作为 `--spill-dir` 溢出目录
- **核心引擎**：
  - [`sfumato-ai/tela`](https://github.com/sfumato-ai/tela) **`v0.6.2+`**（支持 `--extend`、`tela decode`、`tela refmod`、`--stop-after-step 2`）
  - FFmpeg / FFprobe（含 NVDEC CUDA 硬解）
  - MiniMax-H3 模型权重：`minimax-h3-ref2va-nvfp4`、`pika_h3_flex_ref2va_v1_bf16`、`qwen3vl_32b_minimax_h3_nvfp4_awq`、`minimax_h3_video_vae_int8_convrot`
- **Python GPU 质检环境**：Python 3.11+，`insightface` + `onnxruntime-gpu` + `opencv-python` + `numpy`（见 `pipelines/requirements.txt`）
- **可选参考资产与编排**：本地 ComfyUI（`http://127.0.0.1:8188`）、Node.js 22+ 与 DeepSeek Harness (`dsh`)

---

## 快速开始

### 1. 克隆仓库并一键安装全部 3 大 Skill

```powershell
git clone https://github.com/zizhi258/h3-swap-workflow.git
cd h3-swap-workflow

# 一键安装到本机 ~/.gemini/config/skills 与 ~/.dsh/skills
powershell -ExecutionPolicy Bypass -File .\scripts\install-skills.ps1
```

### 2. v3.0 标准四步执行流

完整命令与固定路径见 [skills/minimax-h3-tela-swap/references/cli-recipes.md](skills/minimax-h3-tela-swap/references/cli-recipes.md)：

1. **预检与路由**：`preflight_router.py` → 生成 `preflight_manifest.json` + 按渲染方向排列的高清接触表；
2. **结构化录词与编译**：DSH 对照接触表填 `scene_spec.json` → `compile_prompts.py` 编译并通过 `validate_h3_prompts.py`；
3. **干跑计划 & 探针验证**：`run_pipeline.py --mode all --dry-run` 核对计划 → `--mode probe`（`step2` 或 `full73`）按风险类验证；
4. **正式无损渲染与验收**：`run_pipeline.py --mode render` → 核查 `pipeline_report.json` 与原方向成片。

### 3. 后续持续更新工作流（双向同步）

```powershell
powershell -ExecutionPolicy Bypass -File .\scripts\sync-from-local.ps1
git status
git add -A
git commit -m "feat(skill): update workflow"
git push
```
