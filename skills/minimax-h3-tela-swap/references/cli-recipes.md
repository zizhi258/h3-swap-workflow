# v3.0 · Windows PowerShell 操作手册

使用同一个 PowerShell 会话。`$root` 指向本次任务的新目录。先放好 `guides` 和 `assets`，再执行各阶段。源视频输入要求见 [生产 SOP](production-sop-5070ti.md)。

```powershell
$py = 'C:\project\minimax-h3-tela-swap\.venv\Scripts\python.exe'
$sc = '%USERPROFILE%\.gemini\config\skills\minimax-h3-tela-swap\scripts'
$tela = 'C:\project\tela-windows-x86_64-0.5.20--50系cu134\bin\tela.exe'
$ffmpeg = 'C:\project\tela-windows-x86_64-0.5.20--50系cu134\bin\ffmpeg.exe'
$ffprobe = 'C:\project\tela-windows-x86_64-0.5.20--50系cu134\bin\ffprobe.exe'
$models = 'C:\project\ComfyUI-aki-v3.2\ComfyUI\models'
$spill = 'C:\tela_spill'
$dsh = '%USERPROFILE%\.gemini\config\skills\dsh-operations\scripts\dsh-supervisor.mjs'
$root = 'C:\h3_jobs\example'
$manifest = "$root\preflight\preflight_manifest.json"
$env:PYTHONUTF8 = '1'
```

## 1. 预检

```powershell
& $py "$sc\preflight_router.py" "$root\guides" --target-ref "$root\assets\char_orig.png" --out-dir "$root\preflight" --build-sheets
if ($LASTEXITCODE) { throw 'Preflight failed' }
```

可改传多个 MP4 或 `--job "$root\job.json"`。JSON 相对路径基于该文件目录。`cid` 可省略，默认取文件名并去掉 `_full_数字f`。同目录内有完整片时优先完整片，避免同时扫入旧切片。

```json
{"clips":[{"cid":"A01","path":"guides/A01.mp4","same_ethnicity_risk":false},{"cid":"A02","path":"guides/A02.mp4","skip":true}]}
```

默认 `--segment-frames 277 --overlap 5 --step 8`。`--step` 仅控制面部采样，切镜逐帧计算。其他参数见 `preflight_router.py --help`。

## 2. 编译

按 [JSON 契约](prompt-templates.md) 将 DSH 的结果保存为 `scene_spec.json`。示例检查命令仅适用于示例中的单窗 A01。

```powershell
& $py "$sc\compile_prompts.py" --spec "$root\scene_spec.json" --manifest $manifest --out-dir "$root\prompts"
if ($LASTEXITCODE) { throw 'Prompt compilation failed' }
# 单独诊断示例
& $py "$sc\validate_h3_prompts.py" --prompt "$root\prompts\A01_s1.txt" --windows 1 --wide-shot --no-skirt-words --require-kw 'canvas belt' --require-kw 'folded blue cuffs'
```

## 3. 先看计划，再运行探针和正式链

```powershell
$pipeline = @('--manifest', $manifest, '--prompts-dir', "$root\prompts", '--face-ref', "$root\assets\char_face_1024.png", '--outfit-ref', "$root\assets\outfit_full.png", '--out-dir', "$root\run", '--probe-mode', 'step2')
& $py "$sc\run_pipeline.py" @pipeline --mode all --dry-run
if ($LASTEXITCODE) { throw 'Invalid plan' }
& $py "$sc\run_pipeline.py" @pipeline --mode probe
if ($LASTEXITCODE) { throw 'Inspect pipeline_report.json before continuing' }
& $py "$sc\run_pipeline.py" @pipeline --mode render
```

- `--dry-run` 属于 Python 编排器，只输出命令，不启动子进程或写入通过记录。若省略 `--prompts-dir` 且默认目录无提示文件，可先查看占位计划。指定目录则严格校验。干跑的渲染计划假设探针通过，按需触发的分支取决于实测指标。
- `--mode all` 先完成所有探针，再继续已通过的类别。`--probe-mode full73` 用完整六步单窗取代第二步预览。需要每片单测时将 `--probe-all-clips` 加入公共参数。需在单人身份泄漏时烘焙角色，再加入 `--use-refmod`。`--max-fixes 0` 关闭局部修复。
- 若任务中断，用相同参数重新运行。变更参考图、清单、提示词、脚本或探针设置后重新执行探针。详细状态、审计 JSON 和各步骤日志保存在运行目录。

## 4. 本机 Tela 接口核对

```powershell
& $tela --help
& $tela render --help
& $tela decode --help
& $tela refmod --help
```

本机目录名中的版本与二进制版本不同。实测返回 `sfumato tela 0.6.2 (abi v5)`。帮助确认 `--window-frames 0`，`--stop-after-step 2` 需配合 `-o 路径.safetensors`，`--stop-preview 路径.mp4` 另存预览。`refmod --ref 图:0.92mp --concept character -o 模块路径` 负责烘焙，`render --refmod 模块路径` 负责使用。`decode` 支持后续潜文件的 `:overlap=5` 和 `--crf 0`。

`render` 的简略用法没有完整列出 `--checkpoint` 和 `--decode=off`。本机解析器接受这两个参数，历史成功的潜文件任务也用过它们。升级 Tela 后重新核对。以 [编排器](../scripts/run_pipeline.py) 实际打印的命令为准，不另存手写渲染配方。
