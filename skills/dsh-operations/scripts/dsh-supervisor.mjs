#!/usr/bin/env node
/**
 * DSH Headless Process Supervisor
 *
 * Reliable lifecycle supervision for one or more concurrent `dsh headless` agents:
 *  - Launches `dsh headless --json` and parses NDJSON events in real time
 *  - Captures PID, sessionId, current turn/step, last tool call, and heartbeat timestamps
 *  - Persists atomic JSON status snapshots (`<stateDir>/<jobId>.json`) + readable log (`<stateDir>/<jobId>.log`)
 *  - Dual watchdog: process exit without completion + stall detection (NDJSON idle AND session zstd mtime idle)
 *  - Automatic breakpoint resume via `dsh headless --session-id <id>` when a process exits mid-turn
 *  - `status` subcommand to inspect all active/finished jobs at once
 *
 * Usage:
 *   node dsh-supervisor.mjs run --job <id> --state-dir <dir> --prompt-file <file> [options]
 *     --cwd <dir>                Working directory (default: process.cwd())
 *     --permission-mode <mode>   Default: danger-full-access
 *     --approval-policy <pol>    Default: never
 *     --session-id <id>          Resume an existing session directly
 *     --max-retries <n>          Auto-resume attempts on crash/mid-turn exit (default: 3)
 *     --stall-timeout <sec>      Kill & resume if completely idle for N seconds (default: 420)
 *     --max-steps <n>            Hard circuit breaker on steps/tool calls per session (default: 50; 0 disables, no auto-resume)
 *     --patch <path>             Repeatable extra --patch overlay passed to dsh
 *
 *   node dsh-supervisor.mjs status --state-dir <dir>
 *   node dsh-supervisor.mjs inspect-session --session-id <id>
 */

import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';
import zlib from 'node:zlib';
import { spawn, execFileSync } from 'node:child_process';

const NODE_EXE = process.execPath || 'node';
const DSH_BIN = process.env.DSH_BIN || 'C:\\project\\deepseek-harness\\apps\\cli\\lib\\bin.js';
const DSH_SESSIONS_ROOT = path.join(process.env.DSH_HOME || path.join(os.homedir(), '.dsh'), 'sessions');

function parseArgs(argv) {
  const cmd = argv[0];
  const opts = { patches: [] };
  for (let i = 1; i < argv.length; i++) {
    const a = argv[i];
    if (a === '--patch') {
      opts.patches.push(argv[++i]);
    } else if (a.startsWith('--')) {
      const k = a.slice(2).replace(/-([a-z])/g, (_, c) => c.toUpperCase());
      const next = argv[i + 1];
      if (!next || next.startsWith('--')) {
        opts[k] = true;
      } else {
        opts[k] = next;
        i++;
      }
    }
  }
  return { cmd, opts };
}

function writeJsonAtomic(filePath, obj) {
  fs.mkdirSync(path.dirname(filePath), { recursive: true });
  const tmp = `${filePath}.${process.pid}.tmp`;
  fs.writeFileSync(tmp, JSON.stringify(obj, null, 2), 'utf8');
  fs.renameSync(tmp, filePath);
}

function findSessionZstd(sessionId) {
  if (!sessionId || !fs.existsSync(DSH_SESSIONS_ROOT)) return null;
  for (const ws of fs.readdirSync(DSH_SESSIONS_ROOT)) {
    const p = path.join(DSH_SESSIONS_ROOT, ws, sessionId, 'session.v4.jsonl.zstd');
    if (fs.existsSync(p)) return p;
  }
  return null;
}

function isPidAlive(pid) {
  if (!pid || pid <= 0) return false;
  try {
    process.kill(pid, 0);
    return true;
  } catch {
    return false;
  }
}

function killProcessTree(pid) {
  if (!pid || pid <= 0) return;
  try {
    execFileSync('taskkill', ['/PID', String(pid), '/T', '/F'], { stdio: 'ignore' });
  } catch {
    try { process.kill(pid, 'SIGKILL'); } catch {}
  }
}

function inspectSessionFile(zstdPath) {
  const raw = zlib.zstdDecompressSync(fs.readFileSync(zstdPath)).toString('utf8').trim();
  const events = raw.split(/\r?\n/).map(l => { try { return JSON.parse(l); } catch { return null; } }).filter(Boolean);
  let lastTurn = 0, lastStep = 0, toolCallCount = 0, assistantMessages = 0, lastTool = null, turnEnded = false, finalText = '';
  for (const e of events) {
    if (e.data?.turn) lastTurn = Math.max(lastTurn, Number(e.data.turn) || 0);
    if (e.data?.step) lastStep = Math.max(lastStep, Number(e.data.step) || 0);
    if (e.type === 'tool/call') {
      toolCallCount++;
      lastTool = e.data?.name || lastTool;
    }
    if (e.type === 'turn/end') turnEnded = true;
    if (e.type === 'turn/start') turnEnded = false;
    if (e.type === 'assistant/message') {
      assistantMessages++;
      const blocks = e.data?.message?.content;
      if (Array.isArray(blocks)) {
        const texts = blocks.filter(b => b.type === 'text' && b.text).map(b => b.text);
        if (texts.length) finalText = texts.join('\n');
      }
    }
  }
  const lastEv = events[events.length - 1];
  return {
    zstdPath,
    eventCount: events.length,
    lastEventType: lastEv?.type || null,
    lastEventTime: lastEv?.time ? new Date(lastEv.time).toISOString() : null,
    lastTurn,
    lastStep,
    toolCallCount,
    assistantMessages,
    effectiveSteps: Math.max(lastStep, toolCallCount, assistantMessages),
    lastTool,
    turnEnded,
    finalTextPreview: finalText.slice(0, 600),
  };
}

function cmdStatus(opts) {
  const dir = opts.stateDir;
  if (!dir || !fs.existsSync(dir)) {
    console.log(JSON.stringify({ jobs: [], note: 'state-dir not found' }, null, 2));
    return;
  }
  const files = fs.readdirSync(dir).filter(f => f.endsWith('.json')).sort();
  const now = Date.now();
  const jobs = files.map(f => {
    try {
      const st = JSON.parse(fs.readFileSync(path.join(dir, f), 'utf8'));
      const supAlive = isPidAlive(st.supervisorPid);
      const childAlive = isPidAlive(st.childPid);
      const idleSec = st.lastHeartbeatMs ? Math.round((now - st.lastHeartbeatMs) / 1000) : null;
      return {
        jobId: st.jobId,
        status: st.status,
        supervisorAlive: supAlive,
        childAlive,
        sessionId: st.sessionId,
        attempt: st.attempt,
        step: st.effectiveSteps ?? st.lastStep,
        maxSteps: st.maxSteps ?? null,
        lastTool: st.lastTool,
        lastEventType: st.lastEventType,
        idleSec,
        exitCode: st.exitCode,
        updatedAt: st.updatedAt,
      };
    } catch (err) {
      return { file: f, error: String(err) };
    }
  });
  console.log(JSON.stringify({ checkedAt: new Date().toISOString(), jobs }, null, 2));
}

function cmdInspectSession(opts) {
  const p = findSessionZstd(opts.sessionId);
  if (!p) {
    console.error(`Session not found: ${opts.sessionId}`);
    process.exit(1);
  }
  console.log(JSON.stringify(inspectSessionFile(p), null, 2));
}

async function cmdRun(opts) {
  const jobId = opts.job || `job-${Date.now()}`;
  const stateDir = opts.stateDir || path.join(process.cwd(), '.dsh-supervisor');
  const cwd = opts.cwd || process.cwd();
  const permissionMode = opts.permissionMode || 'danger-full-access';
  const approvalPolicy = opts.approvalPolicy || 'never';
  const maxRetries = Number(opts.maxRetries ?? 3);
  const stallTimeoutSec = Number(opts.stallTimeout ?? 420);
  const maxSteps = Number(opts.maxSteps ?? 50);

  let initialPrompt = opts.prompt || '';
  if (opts.promptFile) {
    initialPrompt = fs.readFileSync(opts.promptFile, 'utf8');
  }
  if (!initialPrompt.trim()) {
    console.error('Missing --prompt or --prompt-file');
    process.exit(2);
  }

  fs.mkdirSync(stateDir, { recursive: true });
  const statusFile = path.join(stateDir, `${jobId}.json`);
  const logFile = path.join(stateDir, `${jobId}.log`);
  const outFile = path.join(stateDir, `${jobId}.result.txt`);

  const log = (msg) => {
    const line = `[${new Date().toISOString()}] ${msg}\n`;
    fs.appendFileSync(logFile, line, 'utf8');
    process.stderr.write(line);
  };

  const state = {
    jobId,
    status: 'starting',
    supervisorPid: process.pid,
    childPid: null,
    sessionId: opts.sessionId || null,
    cwd,
    attempt: 0,
    maxRetries,
    stallTimeoutSec,
    maxSteps,
    lastTurn: 0,
    lastStep: 0,
    toolCalls: 0,
    effectiveSteps: 0,
    lastTool: null,
    lastEventType: null,
    lastHeartbeatMs: Date.now(),
    startedAt: new Date().toISOString(),
    updatedAt: new Date().toISOString(),
    exitCode: null,
    error: null,
    resultFile: outFile,
  };

  const persist = () => {
    state.updatedAt = new Date().toISOString();
    writeJsonAtomic(statusFile, state);
  };
  persist();

  let attempt = 0;
  let completed = false;
  let finalAnswer = '';

  while (attempt <= maxRetries && !completed) {
    attempt++;
    state.attempt = attempt;
    state.status = attempt === 1 ? 'running' : 'retrying';
    state.lastHeartbeatMs = Date.now();
    state.error = null;
    persist();

    const isResume = Boolean(state.sessionId) && (attempt > 1 || Boolean(opts.sessionId));
    const taskPrompt = isResume && attempt > 1
      ? '上轮 DSH 进程在本轮完成前意外中断。请先核对磁盘上已完成的产出文件，不要重复已完成的工作，接着完成剩余任务并输出最终汇报。'
      : initialPrompt;

    const dshArgs = [DSH_BIN, '--profile', 'headless'];
    for (const p of opts.patches) {
      dshArgs.push('--patch', p);
    }
    dshArgs.push('--json', '--permission-mode', permissionMode, '--approval-policy', approvalPolicy);
    if (state.sessionId) {
      dshArgs.push('--session-id', state.sessionId);
    }
    dshArgs.push('-');

    log(`Attempt ${attempt}/${maxRetries + 1} launching dsh headless (sessionId=${state.sessionId || 'new'})`);

    const runResult = await new Promise((resolve) => {
      const child = spawn(NODE_EXE, dshArgs, {
        cwd,
        stdio: ['pipe', 'pipe', 'pipe'],
        windowsHide: true,
      });

      state.childPid = child.pid;
      persist();

      child.stdin.write(taskPrompt, 'utf8');
      child.stdin.end();

      let stdoutBuf = '';
      let sawTurnEnd = false;
      let stalled = false;
      let maxStepsTripped = false;
      let lastZstdMtime = 0;

      const checkStepBreaker = (srcTag) => {
        state.effectiveSteps = Math.max(state.effectiveSteps, state.lastStep, state.toolCalls);
        if (maxSteps > 0 && !maxStepsTripped && !sawTurnEnd && state.effectiveSteps >= maxSteps) {
          maxStepsTripped = true;
          log(`CIRCUIT_BREAKER (${srcTag}): effectiveSteps=${state.effectiveSteps} >= maxSteps=${maxSteps}, killing PID ${child.pid} (no auto-resume)`);
          persist();
          killProcessTree(child.pid);
        }
      };

      const handleEvent = (ev) => {
        state.lastHeartbeatMs = Date.now();
        const type = ev.type || ev.event || 'unknown';
        state.lastEventType = type;

        const sid = ev.sessionId || ev.session_id || ev.data?.sessionId || ev.data?.id;
        if (sid && typeof sid === 'string' && sid.startsWith('session-') && !state.sessionId) {
          state.sessionId = sid;
          log(`Captured sessionId: ${sid}`);
        }
        if (ev.data?.turn) state.lastTurn = Math.max(state.lastTurn, Number(ev.data.turn) || 0);
        if (ev.data?.step) state.lastStep = Math.max(state.lastStep, Number(ev.data.step) || 0);
        if (type === 'tool/call' && ev.data?.name) {
          state.toolCalls++;
          state.lastTool = ev.data.name;
          log(`step=${Math.max(state.lastStep, state.toolCalls)} tool/call=${ev.data.name}`);
        }
        if (type === 'assistant/message') {
          state.effectiveSteps = Math.max(state.effectiveSteps + 1, state.lastStep, state.toolCalls);
          const blocks = ev.data?.message?.content;
          if (Array.isArray(blocks)) {
            const texts = blocks.filter(b => b.type === 'text' && b.text).map(b => b.text);
            if (texts.length) finalAnswer = texts.join('\n');
          }
        }
        if (typeof ev.text === 'string' && ev.text.trim()) {
          finalAnswer = ev.text;
        }
        if (typeof ev.result === 'string' && ev.result.trim()) {
          finalAnswer = ev.result;
        }
        if (type === 'turn/end' || type === 'run/end' || type === 'done' || type === 'final') {
          sawTurnEnd = true;
          log(`Received completion event: ${type}`);
        }
        checkStepBreaker('ndjson');
        persist();
      };

      child.stdout.on('data', (chunk) => {
        stdoutBuf += chunk.toString('utf8');
        let idx;
        while ((idx = stdoutBuf.indexOf('\n')) >= 0) {
          const line = stdoutBuf.slice(0, idx).trim();
          stdoutBuf = stdoutBuf.slice(idx + 1);
          if (!line) continue;
          try {
            handleEvent(JSON.parse(line));
          } catch {
            state.lastHeartbeatMs = Date.now();
            finalAnswer += (finalAnswer ? '\n' : '') + line;
            persist();
          }
        }
      });

      child.stderr.on('data', (chunk) => {
        const txt = chunk.toString('utf8').trim();
        if (txt) {
          log(`[stderr] ${txt.slice(0, 400)}`);
        }
      });

      // Watchdog timer: check NDJSON heartbeat, session.v4.jsonl.zstd mtime, AND step circuit breaker
      const watchdog = setInterval(() => {
        if (state.sessionId) {
          const zp = findSessionZstd(state.sessionId);
          if (zp) {
            const mt = fs.statSync(zp).mtimeMs;
            if (mt > lastZstdMtime) {
              lastZstdMtime = mt;
              state.lastHeartbeatMs = Math.max(state.lastHeartbeatMs, mt);
              try {
                const info = inspectSessionFile(zp);
                state.lastStep = Math.max(state.lastStep, info.lastStep);
                state.toolCalls = Math.max(state.toolCalls, info.toolCallCount);
                state.effectiveSteps = Math.max(state.effectiveSteps, info.effectiveSteps);
                if (info.lastTool) state.lastTool = info.lastTool;
                if (info.turnEnded) sawTurnEnd = true;
              } catch {}
              persist();
            }
          }
        }
        checkStepBreaker('watchdog');
        if (maxStepsTripped) return;
        const idleSec = (Date.now() - state.lastHeartbeatMs) / 1000;
        if (idleSec > stallTimeoutSec) {
          stalled = true;
          log(`WATCHDOG: job idle for ${Math.round(idleSec)}s (> ${stallTimeoutSec}s), killing PID ${child.pid}`);
          killProcessTree(child.pid);
        }
      }, 15000);

      child.on('exit', (code, signal) => {
        clearInterval(watchdog);
        if (stdoutBuf.trim()) {
          try { handleEvent(JSON.parse(stdoutBuf.trim())); } catch {}
        }
        state.childPid = null;
        state.exitCode = code;

        // Cross-check session zstd file if available
        if (state.sessionId) {
          const zp = findSessionZstd(state.sessionId);
          if (zp) {
            try {
              const info = inspectSessionFile(zp);
              state.lastStep = Math.max(state.lastStep, info.lastStep);
              state.toolCalls = Math.max(state.toolCalls, info.toolCallCount);
              state.effectiveSteps = Math.max(state.effectiveSteps, info.effectiveSteps);
              if (info.turnEnded) sawTurnEnd = true;
              if (!finalAnswer && info.finalTextPreview) finalAnswer = info.finalTextPreview;
            } catch {}
          }
        }

        const ok = !maxStepsTripped && !stalled && code === 0 && (sawTurnEnd || Boolean(finalAnswer.trim()));
        log(`Process exited code=${code} signal=${signal} stalled=${stalled} maxStepsTripped=${maxStepsTripped} steps=${state.effectiveSteps} sawTurnEnd=${sawTurnEnd} ok=${ok}`);
        resolve({ ok, code, signal, stalled, maxStepsTripped });
      });
    });

    if (runResult.maxStepsTripped) {
      state.status = 'aborted_max_steps';
      state.error = `Aborted by circuit breaker: effectiveSteps=${state.effectiveSteps} >= maxSteps=${maxSteps}`;
      persist();
      log(`Job ${jobId} ABORTED (${state.error}). Refusing auto-resume; inspect session and split task.`);
      process.exit(3);
    }

    if (runResult.ok) {
      completed = true;
      state.status = 'completed';
      fs.writeFileSync(outFile, finalAnswer || '(completed with no text output)', 'utf8');
      persist();
      log(`Job ${jobId} COMPLETED. Result saved to ${outFile}`);
      console.log(finalAnswer);
      process.exit(0);
    } else {
      state.error = runResult.stalled
        ? `Stalled over ${stallTimeoutSec}s`
        : `Exited mid-turn (code=${runResult.code}, signal=${runResult.signal})`;
      state.status = attempt <= maxRetries ? 'retrying' : 'failed';
      persist();
      if (attempt <= maxRetries) {
        log(`Will auto-resume in 5s (${state.error})...`);
        await new Promise(r => setTimeout(r, 5000));
      }
    }
  }

  state.status = 'failed';
  persist();
  log(`Job ${jobId} FAILED after ${attempt} attempts: ${state.error}`);
  process.exit(1);
}

const { cmd, opts } = parseArgs(process.argv.slice(2));
if (cmd === 'run') {
  cmdRun(opts).catch((err) => {
    console.error(err);
    process.exit(1);
  });
} else if (cmd === 'status') {
  cmdStatus(opts);
} else if (cmd === 'inspect-session') {
  cmdInspectSession(opts);
} else {
  console.error('Usage: dsh-supervisor.mjs <run|status|inspect-session> [options]');
  process.exit(2);
}
