# `sfumato-ai/tela` CLI 实战命令集（RTX 5070 Ti / Blackwell 16GB 定稿 v2.2 / `tela >= 0.6.2`）

> 以下命令以 **Windows PowerShell 5.1**（续行符 `` ` ``）书写，参数已与 [production-sop-5070ti.md](production-sop-5070ti.md) 完全对齐。

---

## 1. Phase 2 基准 73 帧（3 秒）单窗测试

```powershell
& 'C:\project\tela-windows-x86_64-0.5.20--50系cu134\bin\tela.exe' render `
  --models 'C:\project\ComfyUI-aki-v3.2\ComfyUI\models' `
  --checkpoint minimax-h3-ref2va-nvfp4.safetensors `
  --lora pika_h3_flex_ref2va_v1_bf16.safetensors:1.0:branch `
  --knots 1.0,0.972973,0.923077,0.8,0.571429,0.333333,0.0 `
  --spark on `
  --ref 'C:\tela_work\job\refs\char_face_1024.png:0.92mp' `
  --ref 'C:\tela_work\job\refs\outfit_full.png:0.45mp' `
  --ref 'C:\tela_work\job\phase2\guide_73f.mp4:0.40mp' `
  --quant dit=nvfp4a8 --quant attn=fp8 `
  --vram-budget 14500mb --ram-budget 16gb --spill-dir 'C:\tela_spill' --preload-codecs off `
  --size 1312x736 --audio forced --seed 42 `
  --window-frames 0 `
  --prompt '@C:\tela_work\job\phase2\prompt_73f.txt' `
  -o 'C:\tela_work\job\phase2\sample_73f.mp4'
```

---

## 2. Phase 3 多窗口（107f / 22ov）无损潜空间接力配方（v2.2 零闪烁主战）

### 2A. 连续镜头第 1 段（出无损 `.safetensors`，不解码）
```powershell
& 'C:\project\tela-windows-x86_64-0.5.20--50系cu134\bin\tela.exe' render `
  --models 'C:\project\ComfyUI-aki-v3.2\ComfyUI\models' `
  --checkpoint minimax-h3-ref2va-nvfp4.safetensors `
  --lora pika_h3_flex_ref2va_v1_bf16.safetensors:1.0:branch `
  --knots 1.0,0.972973,0.923077,0.8,0.571429,0.333333,0.0 `
  --spark on `
  --ref 'C:\tela_work\job\refs\char_face_1024.png:0.92mp' `
  --ref 'C:\tela_work\job\refs\outfit_full.png:0.45mp' `
  --ref 'C:\tela_work\job\guides\s01.mp4:0.45mp' `
  --quant dit=nvfp4a8 --quant attn=fp8 `
  --vram-budget 14500mb --ram-budget 18gb --spill-dir 'C:\tela_spill' --preload-codecs off `
  --size 1312x736 --audio forced --seed 42 `
  --window-frames 107 --window-overlap 22 --window-blend warmup:4:5 `
  --decode=off `
  --prompt '@C:\tela_work\job\prompts\s01.txt' `
  -o 'C:\tela_work\job\latents\s01.safetensors'
```

### 2B. 同镜头后续接力段（`5` 帧重叠引导片 + `--extend:5:no-audio --prefix-noise-aug 0.08`）
露下体/防红染段把服装图改为 `outfit_full.png:0.65mp:prompt`；引导片起点比上一段终点提前 **5 帧**：
```powershell
& 'C:\project\tela-windows-x86_64-0.5.20--50系cu134\bin\tela.exe' render `
  --models 'C:\project\ComfyUI-aki-v3.2\ComfyUI\models' `
  --checkpoint minimax-h3-ref2va-nvfp4.safetensors `
  --lora pika_h3_flex_ref2va_v1_bf16.safetensors:1.0:branch `
  --knots 1.0,0.972973,0.923077,0.8,0.571429,0.333333,0.0 `
  --spark on `
  --ref 'C:\tela_work\job\refs\char_face_1024.png:0.92mp' `
  --ref 'C:\tela_work\job\refs\outfit_full.png:0.65mp:prompt' `
  --ref 'C:\tela_work\job\guides\s02.mp4:0.45mp' `
  --quant dit=nvfp4a8 --quant attn=fp8 `
  --vram-budget 14500mb --ram-budget 18gb --spill-dir 'C:\tela_spill' --preload-codecs off `
  --size 1312x736 --audio forced --seed 42 `
  --window-frames 107 --window-overlap 22 --window-blend warmup:4:5 `
  --extend 'C:\tela_work\job\latents\s01.safetensors:5:no-audio' --prefix-noise-aug 0.08 `
  --decode=off `
  --prompt '@C:\tela_work\job\prompts\s02.txt' `
  -o 'C:\tela_work\job\latents\s02.safetensors'
```

### 2E. `tela decode` 无损潜空间单次统一解码（零像素叠化闪烁）
```powershell
& 'C:\project\tela-windows-x86_64-0.5.20--50系cu134\bin\tela.exe' decode `
  'C:\tela_work\job\latents\s01.safetensors' `
  'C:\tela_work\job\latents\s02.safetensors:overlap=5' `
  'C:\tela_work\job\latents\s03.safetensors:overlap=5' `
  -o 'C:\tela_work\job\renders\shot_01_03.mp4' `
  --models 'C:\project\ComfyUI-aki-v3.2\ComfyUI\models' `
  --quant vae-video-dec=int8 `
  --vram-budget 14500mb --ram-budget 20gb --spill-dir 'C:\tela_spill' `
  --crf 16 --pix-fmt yuv420p
```

### 2C. 全程 0 人脸纯下身段（防 DiT 往腿间塞人脸）
将上文主脸图与服装图同时改为 `:prompt`：
```powershell
  --ref 'C:\tela_work\job\refs\char_face_1024.png:0.92mp:prompt' `
  --ref 'C:\tela_work\job\refs\outfit_full.png:0.65mp:prompt' `
  --ref 'C:\tela_work\job\guides\s04b.mp4:0.40mp' `
```

### 2D. 顽固近景无脸漂移段逃生舱（拆 `107f` 单窗 + 高清引导 `:0.75mp`）
```powershell
& 'C:\project\tela-windows-x86_64-0.5.20--50系cu134\bin\tela.exe' render `
  --models 'C:\project\ComfyUI-aki-v3.2\ComfyUI\models' `
  --checkpoint minimax-h3-ref2va-nvfp4.safetensors `
  --lora pika_h3_flex_ref2va_v1_bf16.safetensors:1.0:branch `
  --knots 1.0,0.972973,0.923077,0.8,0.571429,0.333333,0.0 `
  --spark on `
  --ref 'C:\tela_work\job\refs\char_face_1024.png:0.92mp:prompt' `
  --ref 'C:\tela_work\job\refs\outfit_full.png:0.45mp' `
  --ref 'C:\tela_work\job\guides\s05a_partA_107f.mp4:0.75mp' `
  --quant dit=nvfp4a8 --quant attn=fp8 `
  --vram-budget 14500mb --ram-budget 16gb --spill-dir 'C:\tela_spill' --preload-codecs off `
  --size 1312x736 --audio forced --seed 42 `
  --window-frames 0 `
  --prompt '@C:\tela_work\job\prompts\s05a_partA.txt' `
  -o 'C:\tela_work\job\renders\s05a_partA.mp4'
```

---

## 3. Phase 4 串行 GPU 三合一体检命令

```powershell
$py = 'C:\project\minimax-h3-tela-swap\.venv\Scripts\python.exe'
$sc = '%USERPROFILE%\.gemini\config\skills\minimax-h3-tela-swap\scripts'

& $py "$sc\audit_clip_gpu.py" --video render.mp4 --target-ref char_orig.png --source-video guide.mp4 --out-json af.json
& $py "$sc\audit_motion_framing.py" --guide guide.mp4 --render render.mp4 --out-json motion.json
& $py "$sc\audit_mar_gpu.py" --guide guide.mp4 --render render.mp4 --out-json mar.json
```

---

## 4. Phase 4 局部 `--facefix` 精修（小窗低内存预算防 headroom 报错）

```powershell
& 'C:\project\tela-windows-x86_64-0.5.20--50系cu134\bin\tela.exe' render `
  --models 'C:\project\ComfyUI-aki-v3.2\ComfyUI\models' `
  --checkpoint minimax-h3-ref2va-nvfp4.safetensors `
  --lora pika_h3_flex_ref2va_v1_bf16.safetensors:1.0:branch `
  --knots 1.0,0.972973,0.923077,0.8,0.571429,0.333333,0.0 `
  --spark on `
  --canvas 'C:\tela_work\job\audit\c00\canvas.mp4' --frames 73 `
  --mask 'C:\tela_work\job\audit\c00\mask.mp4:grow=0' --facefix --denoise 0.65 `
  --ref 'C:\tela_work\job\refs\char_face_1024.png:0.92mp' `
  --audio 'C:\tela_work\job\audit\c00\orig_audio.mp4' `
  --quant dit=nvfp4a8 --quant attn=fp8 `
  --vram-budget 10gb --ram-budget 8gb --spill-dir 'C:\tela_spill' --preload-codecs off `
  --size 1312x736 --seed 42 --window-frames 0 `
  --prompt '@C:\tela_work\job\phase2\facefix_prompt.txt' `
  -o 'C:\tela_work\job\audit\c00\fix_d65.mp4'
```

---

## 5. 其他高频辅助命令

- **硬件与权重诊断**：`tela doctor --json`
- **不渲染仅验窗与 token 预算**：在 `tela render ...` 末尾加 `--dry-run`
- **单人 RefMod 双倍拉力烘焙**：`tela refmod --ref face_front.png:0.92mp --name "Hero" --concept character -o hero_face`（渲染传 `--refmod hero_face:1.0:2`，双人勿用）
- **单窗步间回退排错**：`--window-frames 0 --stop-after-step 2 --stop-preview step2.mp4 -o step2.safetensors`
- **无损 Latent `--extend` 续接**：保留原声必须加 `:no-audio` 且重叠 `5+17k`（如 `:22:no-audio`），最后 `tela decode seg1.safetensors seg2.safetensors:overlap=22 -o out.mp4`
