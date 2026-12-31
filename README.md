# h3-swap-workflow

[![Version](https://img.shields.io/badge/SOP-v2.4.0-blue.svg)](CHANGELOG.md)
[![Engine](https://img.shields.io/badge/tela-v0.6.2%2B-green.svg)](https://github.com/sfumato-ai/tela)
[![GPU](https://img.shields.io/badge/RTX%205070%20Ti-16GB%20Blackwell-76b900.svg)](#硬件与环境要求)
[![License](https://img.shields.io/badge/license-MIT-lightgrey.svg)](LICENSE)

一套面向 **Windows + RTX 5070 Ti 16GB（Blackwell `sm_120`）+ 32GB RAM** 实战打磨定稿的 **MiniMax-H3（`sfumato-ai/tela`）全流程视频换脸 / 角色替换 / 参考图资产生产工程套件（SOP v2.3）**。

整合了全部 **3 大 Agent Skills**、**ComfyUI Krea2 工作流**、**DSH 并发监督调度器**、**GPU 三合一客观质检工具** 与 **参数化长视频精华高光无损流水线**，支持一键安装同步到本机 Agent 目录并持续迭代更新。

---

## 核心特性与实战突破（v2.3）

```mermaid
flowchart LR
    A["原始照片 / 长视频"] --> B["Skill 1: h3-ref-asset-prompts<br/>ComfyUI Krea2 自动抽帧出图<br/>白带精裁 + 紧凑横拼 + C2 写实精修"]
    A --> C["Phase 0.5: scan_highlights.py<br/>NVDEC + GPU 全片扫脸/清晰度/切镜<br/>生成 640×360 Top-K 高清候选图"]
    B --> D["Skill 2 & 3: minimax-h3-tela-swap + dsh-operations<br/>DSH 并发高清看图写词 + 五条硬规自动校验"]
    C --> D
    D --> E["Phase 2: 73 帧 3 秒基准门禁"]
    E --> F["Phase 3–5: run_v23_highlights.py<br/>tela v0.6.2 无损 --extend:5 短链 (≤4段)<br/>guide:0.30mp 同人种活表情 + 双看门狗<br/>tela decode 统一无损解码 + 局部 --facefix"]
    F --> G["独立高光单条 + 0.35s 黑场过渡精华合集<br/>GPU 三合一客观体检报告"]
```

| 痛点 | v2.3 实战定稿解法 | 实测收益 |
|---|---|---|
| **长片每隔 8–12 秒重影闪烁** | 升级 `tela v0.6.2+`，同镜头 `--decode=off` + **`--extend prev.safetensors:5:no-audio`** + **`tela decode :overlap=5`** 一次无损解码 | 段间接缝跳变从 `+53.38` 暴降至 **`-1.19 ~ +1.59`**（一镜到底观感） |
| **连续接力 ≥6 段腿部黑斑/背景雪花** | 实测摸清 6 步蒸馏 LoRA 物理边界：**单链硬控 `≤ 4 段`（30–45s）**、**关闭 `--prefix-noise-aug`**、删 `pores` 改 `smooth natural matte human skin`；超长片拆多条高光短链用 `0.35s` 黑场过渡 | 100% 消除腿部高频噪点黑斑，兼得段内零闪烁与全片高净度 |
| **同人种换脸“瞪眼木头人” vs “写闭眼就串原脸”** | **v2.3 活表情配方**：删 `large dark brown eyes` 与死板 `relaxed lip corners`、逐窗照高清图实写闭眼/皱眉/仰头/微笑神态 + 同人种引导精准降至 **`guide:0.30mp`** + `char_face:0.92mp` | 闭眼高潮地狱测试段 `s_source` 从 `0.689` 暴降至 **`0.141`**（零串脸），同时 1:1 还原闭眼皱眉仰头情绪 |
| **跨骨相大嘴伪人感 / 宽景滚雪球放大** | 禁用夸张大嘴/吐舌词；宽景段过 `validate_h3_prompts.py --wide-shot` 强拦截 `push-in / zoom in` 与近景微解剖词 | 景别误差 `zoom_err_max` 从 `0.57` 压低至 **`0.02–0.12`**，口型自然克制 |
| **露胸/露下体被盖住或红染串色** | 分段挂图矩阵：隐私/裸露交互段服装改 `:0.65mp:prompt`（正文锚定核心袖饰/腰带），0 人脸段主脸亦改 `:prompt` | 彻底根治盖裆、红染与无头段凭空塞脸 |
| **横躺大旋转角（60°–90°）直接穿透原脸** | **v2.4 视频 90° 旋正换脸法**：FFmpeg `transpose=1/2` 把横屏引导旋正成等像素 `736×1312` 竖屏 → 正常换脸 → 反向 `transpose` 旋回 `1312×736`（实测证伪仅旋参考图 `af=0.013`） | 原完全失败的横躺段 `af` 从 `0.048` 暴涨 **7.4×** 至 **`0.371` 闭眼分**，黑发白皮与换装一次到位 |
| **2 小时超长片盲跑算力浪费** | `pipelines/scan_highlights.py`：NVDEC + GPU `buffalo_l` 2 分钟扫完全片，输出 Top-20 `640×360` 高清候选图供勾选再精做 | 1/5 算力拿 95% 成片观感，全部命中 0 切镜正脸甜点镜头 |

---

## 仓库目录结构

```text
h3-swap-workflow/
├── README.md                          # 本文件
├── CHANGELOG.md                       # v2.0 → v2.3 实战实验与架构演进记录
├── LICENSE                            # MIT License
├── docs/
│   └── USAGE_GUIDE.md                 # 开箱即用的 Agent 对话指令模板 & 局部返修口令手册（v2.3）
├── skills/                            # 三大核心 Skill（单一真源）
│   ├── minimax-h3-tela-swap/          # v2.3 视频换脸/换装全流程规范 + 4 个 GPU 体检/校验脚本
│   ├── h3-ref-asset-prompts/          # Krea2 QuadView + ComfyUI 自动抽帧出图/精修/白带精裁/紧凑横拼
│   └── dsh-operations/                # DSH 并发监督 (dsh-supervisor.mjs) + 推理分层/兜底 patch
├── pipelines/                         # 通用参数化长视频高光自动化流水线（v2.3）
│   ├── README.md                      # 流水线分步命令行文档
│   ├── requirements.txt               # Python GPU 体检依赖
│   ├── config.example.json            # 工程配置模板（复制为 config.json 填写本机路径）
│   ├── scan_highlights.py             # Phase 0.5：NVDEC + GPU 全片高光扫描 -> Top-K 640×360 预览图
│   ├── prepare_highlights.py          # Phase 1：821f (3×277f / 5f重叠) 切片 + GPU 逐窗人脸/MAR + 接触表
│   └── run_v23_highlights.py          # Phase 3–5：v2.3 无损短链渲染 + 双看门狗 + tela decode + --facefix + 合集
└── scripts/                           # 本机 Skill 双向同步工具
    ├── install-skills.ps1             # 仓库 skills/ → ~/.gemini/config/skills & ~/.dsh/skills
    └── sync-from-local.ps1            # 本机 ~/.gemini/config/skills → 仓库 skills/（自动脱敏与清缓存）
```

---

## 硬件与环境要求

- **GPU**：NVIDIA RTX 5070 Ti 16GB（Blackwell `sm_120`，CUDA 13.4）或同级别 ≥16GB 显存显卡
- **内存**：≥32GB 系统内存 + NVMe 固态盘作为 `--spill-dir` 溢出目录
- **核心引擎**：
  - [`sfumato-ai/tela`](https://github.com/sfumato-ai/tela) **`v0.6.2+`**（含 `--extend` 无损潜空间续接与 `tela decode`）
  - FFmpeg / FFprobe（含 NVDEC CUDA 硬解支持）
  - MiniMax-H3 模型权重：`minimax-h3-ref2va-nvfp4`、`pika_h3_flex_ref2va_v1_bf16`、`qwen3vl_32b_minimax_h3_nvfp4_awq`、`minimax_h3_video_vae_int8_convrot`
- **Python GPU 质检环境**：Python 3.11+，`insightface` + `onnxruntime-gpu` + `opencv-python` + `numpy`（见 `pipelines/requirements.txt`）
- **可选参考图资产生成**：本地 ComfyUI（`http://127.0.0.1:8188`）+ Krea2 QuadView 工作流（内置于 `skills/h3-ref-asset-prompts/workflows/`）
- **可选子代理编排**：Node.js 22+ 与 DeepSeek Harness (`dsh`)

---

## 快速开始

### 1. 克隆仓库并一键安装 3 大 Skill

```powershell
git clone https://github.com/zizhi258/h3-swap-workflow.git
cd h3-swap-workflow

# 一键安装到本机 ~/.gemini/config/skills 与 ~/.dsh/skills
powershell -ExecutionPolicy Bypass -File .\scripts\install-skills.ps1
```

### 2. 配置 Python GPU 体检虚拟环境

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r pipelines\requirements.txt
```

### 3. 日常使用方式

- **方式 A（推荐 · 对话式全自动）**：安装 Skill 后，直接复制 [docs/USAGE_GUIDE.md](docs/USAGE_GUIDE.md) 中的指令模板发给你的 AI Agent（Antigravity / DSH 等），自动按 v2.3 SOP 执行资产生成、全片高光扫描、写词校验、73 帧门禁与无损出片。
- **方式 B（命令行 · 长视频高光流水线）**：参考 [pipelines/README.md](pipelines/README.md)，复制 `pipelines/config.example.json` 为 `config.json` 后按 Phase 0.5 → Phase 1 → Phase 3–5 依次执行。

### 4. 后续持续更新工作流（双向同步）

当你在本机迭代优化了 Skill 规范或脚本后，一键回拉脱敏并推送到 GitHub：

```powershell
powershell -ExecutionPolicy Bypass -File .\scripts\sync-from-local.ps1
git status
git add -A
git commit -m "feat(skill): update workflow notes"
git push
```
