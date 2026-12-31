---
name: minimax-h3-tela-swap
description: 使用本机 RTX 5070 Ti 和 Tela 0.6.2 的 MiniMax-H3 Ref2VA 进行授权视频的角色与服装替换。适用于长镜头切段、侧卧旋正、逐窗表情与服装提示词、快速探针、潜空间接力、局部修复及成片质检。
metadata:
  version: "3.0.0"
---

# MiniMax-H3 × Tela v3.0 · First-Pass-Right

先把机位、方向、景别和身份泄漏风险写入清单，再分配渲染时间。只处理有权使用的素材。原片与参考图只读，新建独立输出目录。所有 GPU 任务串行执行。

## 执行顺序

1. 运行 [preflight_router.py](scripts/preflight_router.py) 生成 `preflight_manifest.json` 和按渲染方向排列的高清接触表。复核可疑切点、遮挡和无人脸段。跳过 `high_risk_skip`。长视频先选定候选片段。
2. DSH 对照接触表填写 [scene_spec.json 规范](references/prompt-templates.md)。每个角色只建档一次，每窗只写观察结果。用 [compile_prompts.py](scripts/compile_prompts.py) 对照清单编译。编译器调用 [validate_h3_prompts.py](scripts/validate_h3_prompts.py)，失败时修复 JSON 并重编。
3. 用 [run_pipeline.py](scripts/run_pipeline.py) 的 `--mode probe` 按风险类别试跑 73 帧。多人物或差异大的片组用 `--probe-all-clips`。失败时查探针记录，勿直接开长链。
4. 同一输出目录和参数执行 `--mode render`。每段先审计，最多针对原因调整一次。`aborted_at_s1` 后终止该片，跳过后续段和局部修复。每条接力链最多四段。
5. 根据 `pipeline_report.json` 查看旋正空间的身份、运动、口型与接缝数据，再核对原方向成片。`review`、`blocked_probe`、`aborted_at_*` 均不得作为通过交付。

[PowerShell 命令和固定路径](references/cli-recipes.md) · [路由、门禁、断点及验收](references/production-sop-5070ti.md)

生成参考资产可另用 `h3-ref-asset-prompts`。调度 DSH 时遵循 `dsh-operations`，仅传已获授权的素材。
