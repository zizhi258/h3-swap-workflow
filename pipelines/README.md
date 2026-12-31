# 通用参数化长视频高光流水线（SOP v2.3）

本目录提供与本机路径完全解耦、可直接通过 `--config` / CLI 参数复用的 3 阶段自动化脚本：

## 使用步骤

1. **准备配置**：复制 `config.example.json` 为 `config.json`（已被 `.gitignore` 忽略），填入本机 `tela.exe`、`ffmpeg.exe`、`models_dir`、`source_video` 与纯 ASCII `work_dir`（Windows OpenCV 不支持中文路径）。

2. **Phase 0.5：NVDEC + GPU 全片扫脸/清晰度/切镜 -> Top-20 高清候选图（2 小时影片约 2 分钟）**
   ```powershell
   .\.venv\Scripts\python.exe pipelines\scan_highlights.py `
     --config pipelines\config.json `
     --fps 0.5 --win-sec 36 --top-k 20 --min-gap-sec 100
   ```
   产出：`<work_dir>\scan\candidates_sheet_*.jpg`（`640×360`/格 高清预览）与 `candidates_top20.json`。

3. **Phase 1：精准切片 `821f`（`3×277f`，`5f` 潜空间重叠）+ GPU 逐窗人脸/MAR + `640×360` 高清接触表**
   ```powershell
   .\.venv\Scripts\python.exe pipelines\prepare_highlights.py `
     --config pipelines\config.json `
     --ids C02 C07 C08 C17 C18 C19
   ```
   产出：`<work_dir>\guides\<cid>\`、`<work_dir>\grounding\<cid>_hd_A/B.jpg` 与 `<work_dir>\manifest.json`。
   随后通过已安装的 `minimax-h3-tela-swap` + `dsh-operations` Skill 由 DSH 看高清接触表编写 `<work_dir>\prompts\<cid>_s1..s3.txt` 与 `<cid>_meta.json` 并过 `validate_h3_prompts.py` 硬校验。

4. **Phase 3–5：v2.3 无损 `--extend:5` 短链渲染 + 双看门狗 + `tela decode` + 局部 `--facefix` + 0.35s 黑场过渡精华合集**
   ```powershell
   .\.venv\Scripts\python.exe pipelines\run_v23_highlights.py --config pipelines\config.json
   ```
   支持断点续跑（每段 `.safetensors` 与成片均落盘缓存），亦支持 `--only C07 C08` 仅跑指定高光段。
