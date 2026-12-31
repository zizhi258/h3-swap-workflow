---
name: dsh-operations
description: >-
  Operate local DeepSeek Harness (dsh) on Windows: invoke models (such as
  opencode-go / deepseek-v4.1-flash) via dsh headless, inspect and patch
  profiles (web / headless / desktop), manage dsh plugins, check web server
  status/logs, and verify system prompt / context injection (dsh-purge-community
  and prompt-inject.md) from zstd session logs. Use whenever the user asks to
  call a dsh model, configure or debug dsh profiles/plugins, or check whether
  dsh context injection is working.
---

# DSH 本地操作与诊断指南

## 环境与关键路径

- **Node 可执行文件**：`C:\Program Files\nodejs\node.exe`
- **DSH CLI 入口**：`C:\project\deepseek-harness\apps\cli\lib\bin.js`
- **DSH 主目录（`$DSH_HOME`）**：`%USERPROFILE%\.dsh`
  - Profiles：`%USERPROFILE%\.dsh\profiles\{web,headless,desktop}`
  - 凭据文件：`%USERPROFILE%\.dsh\.credentials.yaml`（**禁止打印或输出明文内容**）
  - 上下文注入文件：`%USERPROFILE%\.dsh\prompt-inject.md`
  - Web 启动器：`%USERPROFILE%\.dsh\start-dsh-web.ps1`（默认端口 `3080`）
  - 运行态信息：`%USERPROFILE%\.dsh\run\dsh-web-url.txt`、`dsh-web.pid`
  - 日志与会话：`%USERPROFILE%\.dsh\logs\`、`%USERPROFILE%\.dsh\sessions\`

> 原则：只读查询不要修改用户配置或重启服务；操作凭据时只通过 `dsh` 内置 `credentials` 服务，禁止读取或打印 `.credentials.yaml` 明文。

---

## 1. 调用模型（Headless 模式）

`headless` profile 已配置好：
- 启用本地凭据服务（`credentials: disabled: false`）
- 默认模型：`opencode-go / deepseek-v4.1-flash`（`contextWindow: 1000000`，`maxTokens: 384000`）
- 已挂载 `dsh-purge-community`（自动注入 `prompt-inject.md`，并已禁用依赖 `webServer` 的 `dsh-purge-redteam-ui`）

### 单次调用（纯文本输出）
```powershell
& 'C:\Program Files\nodejs\node.exe' 'C:\project\deepseek-harness\apps\cli\lib\bin.js' `
  headless --approval-policy never "你的提示词"
```

### 常用参数
- **从 stdin 传长文本**：`Get-Content input.txt -Raw | & 'C:\Program Files\nodejs\node.exe' 'C:\project\deepseek-harness\apps\cli\lib\bin.js' headless --approval-policy never -`
- **结构化 JSON 事件流**：加 `--json`
- **续接历史会话**：加 `--session-id <session-id>`
- **允许写入额外目录**：加 `--permission-mode workspace-write --add-dir <abs-path>`

### 临时切换其他模型（零改动配置）
在临时 scratch 目录写一个最小 patch YAML（如切到 `glm-5.3` 或 `cpa` 下的模型），通过 `--patch` 覆盖：
```yaml
- id: agent-default-model
  config:
    provider: opencode-go
    model: glm-5.3
```
如需使用仅在 `web` profile 中定义的 provider（如 `cpa`），按顺序叠加两个 `--patch`：
```powershell
& 'C:\Program Files\nodejs\node.exe' 'C:\project\deepseek-harness\apps\cli\lib\bin.js' `
  --profile headless `
  --patch '%USERPROFILE%\.dsh\profiles\web\cordis.patch.yml' `
  --patch '<temp-model.patch.yml>' `
  --approval-policy never "你的提示词"
```

---

## 2. Profile 与插件管理

### 查看合并后的生效配置
```powershell
& 'C:\Program Files\nodejs\node.exe' 'C:\project\deepseek-harness\apps\cli\lib\bin.js' `
  --profile <web|headless|desktop> --dump-config
```

### 安装 / 移除插件
```powershell
& 'C:\Program Files\nodejs\node.exe' 'C:\project\deepseek-harness\apps\cli\lib\bin.js' `
  plugin --profile <name> add <package-or-file-tgz>
```
- 自定义覆写统一写在 `%USERPROFILE%\.dsh\profiles\<name>\cordis.patch.yml`（不要改 `cordis.yml`）。
- 在 `headless` profile 中，若挂载带 Web UI 的插件（如 `dsh-purge-community`），须在 `cordis.patch.yml` 中禁用依赖 `webServer` 的子插件（例如 `- id: dsh-purge-redteam-ui` + `disabled: true`），否则启动会因缺少 `webServer` 失败。

---

## 3. 验证上下文注入与实际发送模型

会话日志采用 `session.v4.jsonl.zstd` 存储，可用 Node 原生 `zlib.zstdDecompressSync` 解压核验最新会话的 `system/message` 与 `request/header`：

```powershell
& 'C:\Program Files\nodejs\node.exe' -e "
const fs=require('fs'), path=require('path'), zlib=require('zlib');
const root='%USERPROFILE%/.dsh/sessions';
const all=[];
for (const ws of fs.readdirSync(root)) {
  const wp=path.join(root, ws);
  if (!fs.statSync(wp).isDirectory()) continue;
  for (const s of fs.readdirSync(wp)) {
    const sp=path.join(wp, s, 'session.v4.jsonl.zstd');
    if (fs.existsSync(sp)) all.push({ ws, s, sp, m: fs.statSync(sp).mtimeMs });
  }
}
all.sort((a,b)=>b.m-a.m);
const latest=all[0];
const lines=zlib.zstdDecompressSync(fs.readFileSync(latest.sp)).toString('utf8').trim().split(/\r?\n/).map(l=>JSON.parse(l));
const sys=lines.find(o=>o.type==='system/message');
const req=lines.find(o=>o.type==='request/header');
const pi=fs.readFileSync('%USERPROFILE%/.dsh/prompt-inject.md','utf8');
const marker=pi.split(/\r?\n/).find(l=>l.trim().length>10);
const sysStr=JSON.stringify(sys||'');
console.log({
  session: latest.s,
  workspace: latest.ws,
  model: req?.data?.header?.config,
  sysLen: sysStr.length,
  hasPromptInject: marker ? sysStr.includes(marker.slice(0,20)) : false,
  injectPos: marker ? sysStr.indexOf(marker.slice(0,20)) : -1
});
"
```

### 正常判断标准
- `model` 与预期 `provider` / `model` 一致（如 `opencode-go` / `deepseek-v4.1-flash`）。
- 启用 `dsh-purge-community` 时，`hasPromptInject: true`，`sysLen` 通常在 `40,000+` 字符量级，`injectPos` 位于开头附近（约 `140~160`）。

---

## 4. 常见问题排查

| 现象 / 报错 | 原因 | 处理方式 |
|---|---|---|
| `MISSING_CREDENTIAL: ... OPENCODE_GO_API_KEY` | `headless` 默认 `credentials` 被禁用 | 确认 `profiles/headless/cordis.patch.yml` 中存在 `- id: credentials` 且 `disabled: false` |
| `dsh-purge-redteam-ui` 激活失败（缺 `webServer`） | `headless` 无 HTTP 服务 | 在 `profiles/headless/cordis.patch.yml` 禁用 `dsh-purge-redteam-ui` |
| `EADDRINUSE: 127.0.0.1:3080` | `dsh web` 实例已在运行 | 查看 `run/dsh-web-url.txt` 与 `run/dsh-web.pid`，避免重复启动 |
| `patch: entry "redteam-*" not found` | `dsh-purge-community` 清理旧版独立红队包的兼容提示 | 无害警告，不影响 `dsh-purge` 主插件注入 |
| `DSH 0.2.3-alpha.3 未在已验证清单内` | 插件版本兼容提示 | 仍可运行，用第 3 节脚本核验 `hasPromptInject` 即可确认注入是否正常 |

---

## 5. 可靠监督与多 Agent 并发调度（Supervisor）

裸跑 `dsh headless` 在长任务中可能出现无实时输出、卡死无感知、或进程中途退出导致工具调用状态未知。统一使用自带监督脚本 [dsh-supervisor.mjs](./scripts/dsh-supervisor.mjs)：

- **实时 `--json` 心跳 + 原子状态落盘**：写入 `<stateDir>/<jobId>.json`（含 `supervisorPid`、`childPid`、`sessionId`、`step`、`lastTool`、`idleSec`）与 `<stateDir>/<jobId>.log`。
- **双维度看门狗**：同时监控 NDJSON 事件流与 `session.v4.jsonl.zstd` 修改时间；超 `--stall-timeout` 秒完全无推进则自动终止进程树。
- **自动断点续接**：若进程在中途崩溃/被杀/超时退出（未收到 `turn/end`），自动用捕获到的 `--session-id` 重新拉起并提示模型先核对磁盘产出、跳过已完成步骤继续执行。

### 启动单个或并发多个受监督的 DSH Agent
```powershell
& 'C:\Program Files\nodejs\node.exe' '%USERPROFILE%\.gemini\config\skills\dsh-operations\scripts\dsh-supervisor.mjs' run `
  --job stage1 `
  --state-dir 'C:\path\to\supervisor' `
  --prompt-file 'C:\path\to\task.txt' `
  --cwd 'C:\project\tela-windows-x86_64-0.5.20--50系cu134' `
  --max-retries 3 `
  --stall-timeout 600 `
  --max-steps 50
```
- **单会话硬熔断（`--max-steps`）**：默认 `50`（设 `0` 关闭）。`dsh-supervisor.mjs` 同时监控实时 NDJSON `tool/call` 与 `session.v4.jsonl.zstd` 步数；一旦 `effectiveSteps >= maxSteps`，立即强杀进程树、写入 `status: "aborted_max_steps"` 并**拒绝自动 `--session-id` 续接**（退出码 `3`），从根源杜绝单会话跑飞数百轮烧光周额度。常规子任务若触发熔断，应核查原因并拆分成更小的独立短会话重跑。

### 一键查看所有并发 Agent 实时状态
```powershell
& 'C:\Program Files\nodejs\node.exe' '%USERPROFILE%\.gemini\config\skills\dsh-operations\scripts\dsh-supervisor.mjs' status `
  --state-dir 'C:\path\to\supervisor'
```

### 核验任意 Session 的真实执行进度
```powershell
& 'C:\Program Files\nodejs\node.exe' '%USERPROFILE%\.gemini\config\skills\dsh-operations\scripts\dsh-supervisor.mjs' inspect-session `
  --session-id session-xxxxxxxx-xxxx-xxxx-xxxx-xxxxxxxxxxxx
```

---

## 6. 推理档位分层、熔断与双轨兜底规范

- **主配置保持 `high` 不动，按任务临时挂 `--patch` 降档**：
  - `profiles/headless/cordis.patch.yml` 保持默认 `reasoningEffort: high`；
  - **关键机制（重要）**：DSH 的 `--patch` 对 `config:` 是**整块浅替换**（非深合并），因此只读 patch 必须完整包含 `provider` + `model` + `reasoningEffort` 三字段，直接使用内置只读模板 `%USERPROFILE%\.gemini\config\skills\dsh-operations\patches\effort-low.patch.yml`：
    - **强制保持 `high`（不挂降档 patch）**：服装/参考图高清建档（`640×360` 判真实露肤与版型）、编写六段式 H3 提示词、疑难失败段排障（动作漂移/串色/逃生舱）、以及 **Phase 4 露胸/露下体/遮裆/男主下体与串色敏感段复检**；
    - **允许挂 `--patch ...\patches\effort-low.patch.yml`**：长视频总览粗筛选窗、Phase 4 常规外观/构图复检（已有 GPU 三合一客观体检兜底）、`validate_h3_prompts.py` 报出的字面小修（删禁词/微调字数）。
- **杜绝 PowerShell 5.1 管道中文乱码**：禁止直接用 `Get-Content ... | node bin.js headless -` 传中文提示词（PS 5.1 管道默认 ANSI 会把中文变成 `?`）；始终通过 `dsh-supervisor.mjs run --prompt-file <utf8-file>` 以 Node UTF-8 流写入 stdin。
- **高耗时任务拆分与并发控制**：
  - 长视频选窗（如 30–40 分钟整片）按 10 分钟分片派给 3–4 个并发 `dsh` Agent 同时看总览接触表，避免单个 Agent 串行耗时 20+ 分钟；每个子任务独立短会话，严守 `--max-steps 50` 熔断上限。
  - **渲染 + 复检流水线并行**：单卡 GPU 渲染保持串行，同时每出片 1–2 段即并发派发受监督的 `dsh` 视觉复检 Agent（建议并发数 ≤ 2–3，避免 32GB 内存机器上物理空闲过低挤压 Tela 的 host RAM headroom）。
- **防止 `high` 模式过度细抠**：下发视觉复检任务时，在 prompt 中显式限定产出物数量（只抽 2 张图，禁止解全量单帧、像素 RGB 取样或分段音轨 RMS 分析），可将单段复检耗时压缩至 ~0.5–2 分钟。
- **视觉精度红线（严禁只靠 320×180 小缩略图判姿势/露肤）**：
  - 单次喂图上限 **≤ 2 张、宽 1280px**；
  - 涉及服装真实版型建档、露胸/露下体/隐私部位核查、或骑乘/俯仰等关键姿势诊断时，**必须抽取每格 `640×360`（2×2 或 2×4，宽 1280px）高清大图**，并在任务中明确要求**如实客观报告、不得自我审查回避或脑补不存在的遮盖衣物**；320×180 缩略图仅可用于粗略时间线浏览。
- **双轨溢出兜底（撞 OpenCode Go 5h/周上限时，严禁改动主配置）**：
  1. **含图视觉任务 / 露肤高敏写词（首选同源官方按量 API）**：单独叠加 `--patch %USERPROFILE%\.gemini\config\skills\dsh-operations\patches\fallback-deepseek-official.patch.yml`（`deepseek-official / deepseek-flash`，即同源 `DeepSeek-V4.1-Flash` 支持 `text+image` 与 `dsh-purge`；**严禁同时叠加 `web/cordis.patch.yml`**，因后者含 `llm-deepseek: models: []` 会清空官方模型列表；需本机凭据已配置 `DEEPSEEK_API_KEY` 且有余额）。
  2. **纯文本无图改词（次选本地 `cpa`）**：按顺序叠加 `--patch %USERPROFILE%\.dsh\profiles\web\cordis.patch.yml --patch %USERPROFILE%\.gemini\config\skills\dsh-operations\patches\fallback-cpa-text.patch.yml`（`cpa / gpt-6.2-sol`，仅用于纯文本修词，不用于敏感视觉核查）。


