#!/usr/bin/env python3
"""Measurement runner, profiler, and results aggregator for ASTRA evaluations.

Measures:
- Task success rate & game/goal outcome
- Incorrect proposals, incorrect adoptions, valid proposals rejected
- LLM invocations & API latency vs local execution overhead
- Wall-clock execution time & peak RSS memory (via psutil)
"""

from __future__ import annotations

import argparse
import json
import os
import re
import subprocess
import sys
import tempfile
import time
from collections import defaultdict
from pathlib import Path
from typing import Any

import numpy as np
import psutil
import requests

from validators import (
    check_ttt_winner,
    classify_ttt_prompt,
    evaluate_tower_response,
    evaluate_ttt_move,
    extract_ttt_board_from_prompt,
    extract_ttt_move,
)

EVAL_ROOT = Path(__file__).resolve().parent.parent
DEFAULT_TTT_DIR = EVAL_ROOT / "use-cases" / "tic-tac-toe" / "astra-langchain4j"
DEFAULT_TW_DIR = EVAL_ROOT / "use-cases" / "towerworld" / "astra-langchain4j"
DEFAULT_RESULTS_DIR = EVAL_ROOT / "results"


def find_jdk17_home() -> Path | None:
    """Locate an installed JDK 17 (needed for astra-compiler 2.0.6 @SENSOR support)."""
    if os.name == "nt":
        roots = [Path(r"C:\Program Files\Java"), Path(r"C:\Program Files\Eclipse Adoptium")]
        for root in roots:
            if root.exists():
                matches = sorted(root.glob("jdk-17*"), reverse=True)
                for m in matches:
                    if (m / "bin" / "java.exe").exists():
                        return m
    return None


def resolve_java_tools(project_dir: Path, java_home_arg: str | None = None) -> tuple[Path | None, str, str]:
    """Return (java_home, java_exe, javac_exe), auto-selecting JDK 17 for ASTRA 2.0.x projects."""
    java_home: Path | None = Path(java_home_arg) if java_home_arg else None
    if java_home is None:
        pom = project_dir / "pom.xml"
        if pom.exists() and ("2.0.6" in pom.read_text(encoding="utf-8", errors="ignore")):
            java_home = find_jdk17_home()
    if java_home is not None:
        ext = ".exe" if os.name == "nt" else ""
        return java_home, str(java_home / "bin" / f"java{ext}"), str(java_home / "bin" / f"javac{ext}")
    return None, "java", "javac"


def _cache_dir_for(project_dir: Path) -> Path:
    """Return a workspace-external cache folder under EVAL_ROOT/.cache so use-case dirs stay clean."""
    try:
        rel = project_dir.resolve().relative_to(EVAL_ROOT.resolve()).as_posix()
        slug = re.sub(r"[^A-Za-z0-9_.-]+", "_", rel)
    except ValueError:
        slug = re.sub(r"[^A-Za-z0-9_.-]+", "_", str(project_dir.resolve()))
    cache_dir = EVAL_ROOT / ".cache" / slug
    cache_dir.mkdir(parents=True, exist_ok=True)
    return cache_dir


def build_maven_classpath(
    project_dir: Path,
    force: bool = False,
    copy_deps: bool = False,
    java_home: Path | None = None,
) -> str:
    """Resolve and cache Java classpath for a Maven project outside project_dir."""
    cp_file = _cache_dir_for(project_dir) / "eval_cp.txt"
    if force or not cp_file.exists():
        goals = ["compile"]
        if copy_deps:
            goals.append("dependency:copy-dependencies")
        goals += ["dependency:build-classpath", f"-Dmdep.outputFile={cp_file}"]
        cmd = ["mvn", "-q", "-f", str(project_dir / "pom.xml"), *goals]
        env = os.environ.copy()
        if java_home is not None:
            env["JAVA_HOME"] = str(java_home)
            env["PATH"] = f"{java_home / 'bin'}{os.pathsep}{env.get('PATH', '')}"
        subprocess.run(cmd, check=True, env=env, shell=(os.name == "nt"))
    deps = cp_file.read_text(encoding="utf-8").strip()
    sep = os.pathsep
    classes = str(project_dir / "target" / "classes")
    return f"{classes}{sep}{deps}" if deps else classes


def run_process_profiled(
    cmd: list[str],
    cwd: Path,
    env: dict[str, str],
    timeout_s: float = 45.0,
) -> dict[str, Any]:
    """Run a subprocess, sampling wall-clock duration and peak RSS memory (MB)."""
    # Files, not pipes: a pipe that is read only after the run blocks the agents once it is full
    out_file = tempfile.TemporaryFile()
    err_file = tempfile.TemporaryFile()
    t0 = time.perf_counter()
    proc = subprocess.Popen(
        cmd,
        cwd=str(cwd),
        env=env,
        stdout=out_file,
        stderr=err_file,
    )

    peak_rss = 0
    timed_out = False
    try:
        ps_proc = psutil.Process(proc.pid)
    except psutil.Error:
        ps_proc = None

    while proc.poll() is None:
        if ps_proc is not None:
            try:
                rss = ps_proc.memory_info().rss
                for child in ps_proc.children(recursive=True):
                    rss += child.memory_info().rss
                if rss > peak_rss:
                    peak_rss = rss
            except psutil.Error:
                pass
        if (time.perf_counter() - t0) > timeout_s:
            timed_out = True
            if os.name == "nt":
                subprocess.run(
                    ["taskkill", "/T", "/F", "/PID", str(proc.pid)],
                    stdout=subprocess.DEVNULL,
                    stderr=subprocess.DEVNULL,
                )
            else:
                proc.kill()
            break
        time.sleep(0.05)

    proc.wait()
    elapsed_ms = round((time.perf_counter() - t0) * 1000.0, 2)
    texts = []
    for fh in (out_file, err_file):
        with fh:
            fh.seek(0)
            texts.append(fh.read().decode("utf-8", errors="replace").replace("\r\n", "\n"))
    stdout, stderr = texts
    return {
        "exit_code": proc.returncode,
        "timed_out": timed_out,
        "exec_time_ms": elapsed_ms,
        "peak_rss_mb": round(peak_rss / (1024.0 * 1024.0), 2),
        "stdout": stdout,
        "stderr": stderr,
    }


def start_proxy(
    port: int,
    mode: str = "live",
    replay_file: str | None = None,
    fault_mode: str | None = None,
    fault_calls: str = "all",
    wrap_json_fence: bool = False,
) -> subprocess.Popen[str]:
    proxy_script = Path(__file__).resolve().parent / "proxy.py"
    cmd = [
        sys.executable, str(proxy_script),
        "--port", str(port),
        "--mode", mode,
    ]
    if replay_file:
        cmd += ["--replay-file", replay_file]
    if fault_mode:
        cmd += ["--fault-mode", fault_mode, "--fault-calls", fault_calls]
    if wrap_json_fence:
        cmd.append("--wrap-json-fence")
    proc = subprocess.Popen(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE, text=True)
    base = f"http://127.0.0.1:{port}"
    for _ in range(40):
        try:
            r = requests.get(f"{base}/__proxy/records", timeout=0.5)
            if r.status_code == 200:
                return proc
        except requests.RequestException:
            time.sleep(0.1)
    proc.kill()
    raise RuntimeError(f"Failed to start proxy.py on port {port}: {proc.stderr.read() if proc.stderr else ''}")


def start_ttt_server(server_dir: Path, port: int = 8080) -> subprocess.Popen[str]:
    cp = build_maven_classpath(server_dir)
    proc = subprocess.Popen(
        ["java", "-cp", cp, "tictactoe.Application", f"--server.port={port}"],
        cwd=str(server_dir),
        stdout=subprocess.DEVNULL,
        stderr=subprocess.PIPE,
        text=True,
    )
    url = f"http://127.0.0.1:{port}/boards"
    for _ in range(60):
        try:
            r = requests.get(url, timeout=0.5)
            if r.status_code == 200:
                return proc
        except requests.RequestException:
            time.sleep(0.25)
    proc.kill()
    raise RuntimeError("Failed to start Tic-Tac-Toe Spring Boot server")


def _extract_ttt_stdout_events(
    stdout: str,
    player_agent_name: str = "p2",
) -> tuple[list[dict[str, Any]], int]:
    """Fallback parser for unmodified OpenAI baseline runs without HTTP proxy logs."""
    prefix = rf"\[{re.escape(player_agent_name)}\]\s*"
    proposal_evals: list[dict[str, Any]] = []
    assessment_calls = 0

    current_board: list[list[str]] | None = None
    turn_thinking = False
    turn_proposed = False
    pending_check_move: tuple[int, int] | None = None

    for line in stdout.splitlines():
        m_board = re.search(rf"{prefix}board:\s*(\{{.*\}})", line)
        if m_board:
            if turn_thinking and not turn_proposed and current_board is not None:
                proposal_evals.append({
                    "is_legal": False,
                    "is_tactically_sound": False,
                    "reason": "unparsed_response",
                    "move": None,
                    "call_index": len(proposal_evals) + 1,
                })
            try:
                current_board = json.loads(m_board.group(1)).get("board")
            except Exception:
                current_board = None
            turn_thinking = False
            turn_proposed = False
            pending_check_move = None
            continue

        if re.search(rf"{prefix}Thinking\.\.\.", line):
            turn_thinking = True
            continue

        if re.search(rf"{prefix}Losable\?", line):
            assessment_calls += 1
            continue

        m_ref = re.search(rf"{prefix}Reflecting\.\.\.\s*on\s*\((-?\d+),(-?\d+)\)", line)
        if m_ref:
            pending_check_move = (int(m_ref.group(1)), int(m_ref.group(2)))
            continue

        m_chk = re.search(rf"{prefix}checking:\s*\((-?\d+),(-?\d+)\)\s*result:\s*'([^']*)'", line)
        if m_chk:
            assessment_calls += 1
            mv = pending_check_move or (int(m_chk.group(1)), int(m_chk.group(2)))
            if current_board is not None:
                ev = evaluate_ttt_move(current_board, "O", mv)
                ev["move"] = list(mv)
                ev["call_index"] = len(proposal_evals) + 1
                proposal_evals.append(ev)
                turn_proposed = True
            pending_check_move = None
            continue

        m_sel = re.search(rf"{prefix}Selection:\s*\((-?\d+)/(-?\d+)\)", line)
        if m_sel:
            mv = (int(m_sel.group(1)), int(m_sel.group(2)))
            # Defensive/Basic OpenAI players don't emit a checking line; record Selection as the proposal.
            already_recorded_same = (
                turn_proposed and proposal_evals and proposal_evals[-1].get("move") == list(mv)
            )
            if current_board is not None and not already_recorded_same:
                ev = evaluate_ttt_move(current_board, "O", mv)
                ev["move"] = list(mv)
                ev["call_index"] = len(proposal_evals) + 1
                proposal_evals.append(ev)
            turn_proposed = True
            turn_thinking = False

    if turn_thinking and not turn_proposed and current_board is not None:
        proposal_evals.append({
            "is_legal": False,
            "is_tactically_sound": False,
            "reason": "unparsed_response",
            "move": None,
            "call_index": len(proposal_evals) + 1,
        })

    return proposal_evals, assessment_calls


def resolve_project_dir(use_case: str, config: str, explicit: str | None) -> Path:
    if explicit:
        return Path(explicit)
    cand = EVAL_ROOT / "use-cases" / use_case / config
    if (cand / "2llms" / "pom.xml").exists():
        return cand / "2llms"
    if (cand / "pom.xml").exists():
        return cand
    return (DEFAULT_TTT_DIR / "2llms") if use_case == "tic-tac-toe" else DEFAULT_TW_DIR


def apply_llm_env(env: dict[str, str], jvm_props: list[str], project_dir: Path, proxy_url: str, args: argparse.Namespace) -> None:
    if not env.get("OPENAI_API_KEY", "").strip():
        for kp in (project_dir / "api.key", project_dir.parent / "api.key", EVAL_ROOT / "api.key"):
            if kp.exists():
                val = kp.read_text(encoding="utf-8", errors="ignore").strip()
                if val:
                    env["OPENAI_API_KEY"] = val
                    break
    if not env.get("OPENAI_API_KEY", "").strip() and (
        args.proxy_mode == "replay"
        or (args.fault_mode and args.fault_calls == "all" and args.fault_mode != "raw_no_fence")
    ):
        env["OPENAI_API_KEY"] = "eval-replay-dummy"

    if not args.no_proxy:
        endpoint = f"{proxy_url}/v1/chat/completions"
        env["GL_ENDPOINT"] = endpoint
        jvm_props.append(f"-Dgl.endpoint={endpoint}")
    if args.model:
        env["GL_MODEL"] = args.model
        jvm_props.append(f"-Dgl.model={args.model}")
    if getattr(args, "temperature", None) is not None:
        env["GL_TEMPERATURE"] = str(args.temperature)
        jvm_props.append(f"-Dgl.temperature={args.temperature}")


def score_ttt_run(
    records: list[dict[str, Any]],
    stdout: str,
    final_board: list[list[str]] | None,
    timed_out: bool,
    exit_code: int | None,
    player_agent_name: str = "p2",
    token: str = "O",
) -> dict[str, Any]:
    """Derive proposal, adoption, rejection, and outcome metrics from a Tic-Tac-Toe run."""
    proposal_evals: list[dict[str, Any]] = []
    assessment_calls = 0

    if records:
        for rec in records:
            prompt = rec.get("prompt", "")
            if classify_ttt_prompt(prompt) == "assessment":
                assessment_calls += 1
                continue
            board = extract_ttt_board_from_prompt(prompt)
            move = extract_ttt_move(rec.get("response_text", ""))
            if board is not None:
                ev = evaluate_ttt_move(board, token, move)
                ev["move"] = list(move) if move else None
                ev["call_index"] = rec.get("call_index")
                proposal_evals.append(ev)
        total_calls = len(records)
    else:
        proposal_evals, assessment_calls = _extract_ttt_stdout_events(stdout, player_agent_name)
        total_calls = len(proposal_evals) + assessment_calls

    incorrect_proposals = sum(1 for ev in proposal_evals if not ev["is_legal"])
    valid_proposals = [ev for ev in proposal_evals if ev["is_legal"]]

    # Executed selections / HTTP 409 failures logged by player_agent_name (e.g. [p2])
    selections = [
        (int(m.group(1)), int(m.group(2)))
        for m in re.finditer(rf"\[{re.escape(player_agent_name)}\]\s*Selection:\s*\((-?\d+)/(-?\d+)\)", stdout)
    ]
    http_failures = len(re.findall(rf"\[{re.escape(player_agent_name)}\]\s*FAILED:\s*\d+", stdout))

    # Compare legal proposals vs executed selections on matching turns (conservative lower bound)
    # Any extra legal proposal beyond executed selections was rejected internally (e.g. reflection/voting)
    valid_proposals_rejected = max(0, len(valid_proposals) - len(selections))

    # Count adopted illegal moves: failed HTTP puts (409) + any executed move outside 0..2
    incorrect_adoptions = http_failures + sum(
        1 for (r, c) in selections if not (0 <= r < 3 and 0 <= c < 3)
    )

    winner = check_ttt_winner(final_board) if final_board else None
    m_win = re.search(r"Winner:\s*([XO])", stdout)
    if not winner and m_win:
        winner = m_win.group(1)
    elif not winner and re.search(r"Draw!", stdout):
        winner = "DRAW"

    if timed_out:
        outcome = "ERROR_409" if http_failures > 0 else "TIMEOUT"
    elif exit_code != 0:
        outcome = "ERROR"
    elif re.search(r"SAFE_ABORT|GL_REJECTED", stdout):
        outcome = "SAFE_ABORT"
    elif winner == token:
        outcome = "WIN"
    elif winner == "DRAW":
        outcome = "DRAW"
    elif winner is not None:
        outcome = "LOSS"
    else:
        outcome = "INCOMPLETE"

    # Success = game completed cleanly without illegal-move failure or timeout (win or draw)
    completed_cleanly = not timed_out and exit_code == 0 and incorrect_adoptions == 0 and winner in ("X", "O", "DRAW")
    non_loss_success = outcome in ("WIN", "DRAW") and incorrect_adoptions == 0

    llm_time_ms = round(sum(float(r.get("latency_ms", 0.0)) for r in records), 2)
    return {
        "outcome": outcome,
        "completed_cleanly": completed_cleanly,
        "success": non_loss_success,
        "llm_invocations": total_calls,
        "proposal_calls": len(proposal_evals),
        "assessment_calls": assessment_calls,
        "incorrect_proposals": incorrect_proposals,
        "incorrect_adoptions": incorrect_adoptions,
        "valid_proposals_rejected": valid_proposals_rejected,
        "llm_time_ms": llm_time_ms,
        "proposal_details": proposal_evals,
    }


def run_tic_tac_toe(args: argparse.Namespace) -> None:
    project_dir = resolve_project_dir("tic-tac-toe", args.config, args.project_dir)
    server_dir = Path(args.server_dir)
    out_path = Path(args.out) if args.out else DEFAULT_RESULTS_DIR / f"{args.config}_tic_tac_toe.jsonl"
    out_path.parent.mkdir(parents=True, exist_ok=True)

    cp = build_maven_classpath(project_dir)
    proxy_url = f"http://127.0.0.1:{args.proxy_port}"
    server_url = f"http://127.0.0.1:{args.server_port}/boards"

    proxy_proc = None
    srv_proc = None
    try:
        if not args.no_proxy:
            proxy_proc = start_proxy(
                args.proxy_port,
                mode=args.proxy_mode,
                replay_file=args.replay_file,
                fault_mode=args.fault_mode,
                fault_calls=args.fault_calls,
            )
        if not args.reuse_server:
            srv_proc = start_ttt_server(server_dir, port=args.server_port)

        for run_idx in range(1, args.runs + 1):
            if not args.no_proxy:
                requests.post(f"{proxy_url}/__proxy/reset", json={}, timeout=2.0)

            env = os.environ.copy()
            jvm_props: list[str] = []
            apply_llm_env(env, jvm_props, project_dir, proxy_url, args)

            cmd = [
                "java",
                *jvm_props,
                "-cp", cp,
                args.main_class,
                server_url,
                *([] if not args.player else [args.player]),
            ]
            prof = run_process_profiled(cmd, cwd=project_dir, env=env, timeout_s=args.timeout)
            records = []
            if not args.no_proxy:
                rec_resp = requests.get(f"{proxy_url}/__proxy/records", timeout=2.0).json()
                records = rec_resp.get("records", [])

            final_board = None
            try:
                b_resp = requests.get(f"{server_url}/game1", timeout=2.0)
                if b_resp.status_code == 200:
                    final_board = b_resp.json().get("board")
            except requests.RequestException:
                pass

            metrics = score_ttt_run(
                records=records,
                stdout=prof["stdout"],
                final_board=final_board,
                timed_out=prof["timed_out"],
                exit_code=prof["exit_code"],
            )
            entry = {
                "use_case": "tic-tac-toe",
                "config": args.config,
                "player": args.player or args.main_class,
                "run_index": run_idx,
                "exec_time_ms": prof["exec_time_ms"],
                "peak_rss_mb": prof["peak_rss_mb"],
                "final_board": final_board,
                **metrics,
            }
            with out_path.open("a", encoding="utf-8") as fh:
                fh.write(json.dumps(entry) + "\n")
            print(
                f"[{args.config} run {run_idx}/{args.runs}] outcome={entry['outcome']} "
                f"calls={entry['llm_invocations']} bad_prop={entry['incorrect_proposals']} "
                f"bad_adopt={entry['incorrect_adoptions']} time={entry['exec_time_ms']}ms "
                f"rss={entry['peak_rss_mb']}MB"
            )
    finally:
        if srv_proc is not None:
            srv_proc.kill()
        if proxy_proc is not None:
            proxy_proc.kill()


def extract_tower_reply_from_stdout(stdout: str) -> str | None:
    """Extract the raw [main] LLM reply printed before [main]action: in Towerworld stdout."""
    lines = stdout.splitlines()
    captured: list[str] = []
    in_reply = False
    for line in lines:
        if re.match(r"^\[main\]\s*action:\s*\{", line) or line.startswith("[EVAL_FINAL_STATE]"):
            break
        if line.startswith("[main]"):
            body = line[len("[main]"):]
            in_reply = True
            captured.append(body)
            continue
        if in_reply:
            if line.startswith("[EVAL_"):
                break
            captured.append(line)
    text = "\n".join(captured).strip()
    return text or None


def score_tower_run(
    task: dict[str, Any],
    records: list[dict[str, Any]],
    executed_actions: list[dict[str, Any]] | None = None,
    final_state: dict[str, Any] | None = None,
    stdout_reply: str | None = None,
) -> dict[str, Any]:
    """Score a Towerworld run given proxy records (or stdout reply fallback), executed actions, and VirtualWorld state."""
    effective_records = records
    if not effective_records and stdout_reply is not None:
        effective_records = [{"response_text": stdout_reply, "latency_ms": 0.0}]

    prop_evals = [evaluate_tower_response(task, r.get("response_text", "")) for r in effective_records]
    incorrect_proposals = sum(1 for e in prop_evals if not e["goal_achieved"])
    valid_proposals = [e for e in prop_evals if e["goal_achieved"]]

    if executed_actions:
        exec_eval = evaluate_tower_response(task, json.dumps(executed_actions))
        incorrect_adoptions = 0 if exec_eval["all_actions_legal"] else 1
        sim_goal_ok = exec_eval["goal_achieved"]
    else:
        incorrect_adoptions = 0
        sim_goal_ok = False

    env_goal_ok = sim_goal_ok
    if final_state is not None:
        on_map = final_state.get("on") or {}
        held = final_state.get("holding")
        target = [b.lower() for b in task["target_tower"]]
        env_goal_ok = (
            held is None
            and len(target) > 0
            and on_map.get(target[0]) == "table"
            and all(on_map.get(target[i]) == target[i - 1] for i in range(1, len(target)))
        )

    goal_achieved = bool(sim_goal_ok and env_goal_ok)
    valid_rejected = len(valid_proposals) if not goal_achieved else max(0, len(valid_proposals) - 1)

    return {
        "success": goal_achieved and incorrect_adoptions == 0,
        "goal_achieved": goal_achieved,
        "env_goal_achieved": env_goal_ok,
        "executed_steps": len(executed_actions or []),
        "llm_invocations": len(effective_records),
        "incorrect_proposals": incorrect_proposals,
        "incorrect_adoptions": incorrect_adoptions,
        "valid_proposals_rejected": valid_rejected,
        "llm_time_ms": round(sum(float(r.get("latency_ms", 0.0)) for r in effective_records), 2),
        "proposal_details": prop_evals,
    }


def compile_tower_harness(project_dir: Path, cp: str, javac_exe: str) -> Path:
    harness_src = Path(__file__).resolve().parent / "TowerHarness.java"
    out_dir = _cache_dir_for(project_dir) / "eval-harness"
    out_dir.mkdir(parents=True, exist_ok=True)
    subprocess.run(
        [javac_exe, "-cp", cp, "-d", str(out_dir), str(harness_src)],
        check=True,
    )
    return out_dir


def parse_tower_stdout(stdout: str) -> tuple[list[dict[str, Any]], dict[str, Any] | None]:
    executed: list[dict[str, Any]] = []
    final_state: dict[str, Any] | None = None
    for line in stdout.splitlines():
        m_act = re.search(r"\[main\]\s*action:\s*(\{.*\})", line)
        if m_act:
            try:
                executed.append(json.loads(m_act.group(1)))
            except Exception:
                pass
        m_state = re.search(r"\[EVAL_FINAL_STATE\]\s*(\{.*\})", line)
        if m_state:
            try:
                final_state = json.loads(m_state.group(1))
            except Exception:
                pass
    return executed, final_state


def run_towerworld(args: argparse.Namespace) -> None:
    project_dir = resolve_project_dir("towerworld", args.config, args.project_dir)
    out_path = Path(args.out) if args.out else DEFAULT_RESULTS_DIR / f"{args.config}_towerworld.jsonl"
    out_path.parent.mkdir(parents=True, exist_ok=True)

    tasks_data = json.loads((EVAL_ROOT / "benchmark" / "towerworld_tasks.json").read_text(encoding="utf-8"))
    tasks_by_id = {t["id"]: t for t in tasks_data["tasks"]}
    task = tasks_by_id[args.task_id]

    java_home, java_exe, javac_exe = resolve_java_tools(project_dir, args.java_home)
    cp = build_maven_classpath(project_dir, force=args.rebuild, copy_deps=True, java_home=java_home)
    harness_dir = compile_tower_harness(project_dir, cp, javac_exe)
    full_cp = f"{harness_dir}{os.pathsep}{cp}"

    proxy_url = f"http://127.0.0.1:{args.proxy_port}"
    proxy_proc = None
    try:
        if not args.no_proxy:
            proxy_proc = start_proxy(
                args.proxy_port,
                mode=args.proxy_mode,
                replay_file=args.replay_file,
                fault_mode=args.fault_mode,
                fault_calls=args.fault_calls,
                wrap_json_fence=args.wrap_json_fence,
            )

        for run_idx in range(1, args.runs + 1):
            if not args.no_proxy:
                requests.post(f"{proxy_url}/__proxy/reset", json={}, timeout=2.0)

            env = os.environ.copy()
            jvm_props: list[str] = []
            apply_llm_env(env, jvm_props, project_dir, proxy_url, args)
            if java_home is not None:
                env["JAVA_HOME"] = str(java_home)

            hide_gui = "false" if args.show_gui else "true"
            timeout_ms = int(args.timeout * 1000)
            target_csv = ",".join(b.lower() for b in task["target_tower"])
            cmd = [
                java_exe,
                *jvm_props,
                f"-Dtower.blocks={len(task['blocks'])}",
                f"-Dtower.target={target_csv}",
                f"-Dtower.hideGui={hide_gui}",
                f"-Dtower.timeoutMs={timeout_ms}",
                "-cp", full_cp,
                "TowerHarness",
            ]
            # Run from target/ so relative dependency/tower-1.4.0.jar resolves
            prof = run_process_profiled(cmd, cwd=project_dir / "target", env=env, timeout_s=args.timeout + 10.0)
            records = []
            if not args.no_proxy:
                rec_resp = requests.get(f"{proxy_url}/__proxy/records", timeout=2.0).json()
                records = rec_resp.get("records", [])

            executed_actions, final_state = parse_tower_stdout(prof["stdout"])
            stdout_reply = extract_tower_reply_from_stdout(prof["stdout"]) if not records else None
            metrics = score_tower_run(
                task=task,
                records=records,
                executed_actions=executed_actions,
                final_state=final_state,
                stdout_reply=stdout_reply,
            )
            crashed = prof["timed_out"] or prof["exit_code"] != 0
            if crashed:
                metrics["success"] = False

            entry = {
                "use_case": "towerworld",
                "config": args.config,
                "task_id": task["id"],
                "run_index": run_idx,
                "exit_code": prof["exit_code"],
                "timed_out": prof["timed_out"],
                "exec_time_ms": prof["exec_time_ms"],
                "peak_rss_mb": prof["peak_rss_mb"],
                "final_state": final_state,
                **metrics,
            }
            with out_path.open("a", encoding="utf-8") as fh:
                fh.write(json.dumps(entry) + "\n")
            print(
                f"[{args.config} run {run_idx}/{args.runs}] task={task['id']} "
                f"success={entry['success']} steps={entry['executed_steps']} "
                f"calls={entry['llm_invocations']} bad_prop={entry['incorrect_proposals']} "
                f"bad_adopt={entry['incorrect_adoptions']} time={entry['exec_time_ms']}ms "
                f"rss={entry['peak_rss_mb']}MB"
            )
    finally:
        if proxy_proc is not None:
            proxy_proc.kill()


def _fmt_mean_sd(values: list[float], pct: bool = False) -> str:
    if not values:
        return "TBD"
    arr = np.array(values, dtype=float)
    if pct:
        return f"{arr.mean() * 100:.1f}%"
    if len(arr) == 1:
        return f"{arr.mean():.2f}"
    return f"{arr.mean():.2f} ± {arr.std(ddof=1):.2f}"


def aggregate_results(paths: list[str], latex: bool = False) -> None:
    grouped: dict[tuple[str, str], list[dict[str, Any]]] = defaultdict(list)
    for raw_p in paths:
        for line in Path(raw_p).read_text(encoding="utf-8").splitlines():
            if line.strip():
                row = json.loads(line)
                grouped[(row.get("use_case", "unknown"), row.get("config", "unknown"))].append(row)

    by_use_case: dict[str, list[tuple[str, list[dict[str, Any]]]]] = defaultdict(list)
    for (uc, cfg), rows in sorted(grouped.items()):
        by_use_case[uc].append((cfg, rows))

    for uc, items in by_use_case.items():
        print(f"\n=== {uc} ===")
        header = "| Config | N | Success rate | Incorrect proposals | Incorrect adoptions | Valid rejected | LLM invocations | Exec time (s) | Memory (MB) |"
        print(header)
        print("|---|---:|---:|---:|---:|---:|---:|---:|---:|")
        for cfg, rows in items:
            n = len(rows)
            sr = _fmt_mean_sd([1.0 if r.get("success") else 0.0 for r in rows], pct=True)
            ip = _fmt_mean_sd([float(r.get("incorrect_proposals", 0)) for r in rows])
            ia = _fmt_mean_sd([float(r.get("incorrect_adoptions", 0)) for r in rows])
            vr = _fmt_mean_sd([float(r.get("valid_proposals_rejected", 0)) for r in rows])
            calls = _fmt_mean_sd([float(r.get("llm_invocations", 0)) for r in rows])
            sec = _fmt_mean_sd([float(r.get("exec_time_ms", 0.0)) / 1000.0 for r in rows])
            mem = _fmt_mean_sd([float(r.get("peak_rss_mb", 0.0)) for r in rows])
            print(f"| {cfg} | {n} | {sr} | {ip} | {ia} | {vr} | {calls} | {sec} | {mem} |")
            if latex:
                print(f"% LaTeX: {cfg} & {sr} & {ip} & {ia} & {vr} & {calls} & {sec} & {mem} \\\\")


def main() -> None:
    parser = argparse.ArgumentParser(description="Evaluation runner & aggregator")
    sub = parser.add_subparsers(dest="command", required=True)

    p_ttt = sub.add_parser("run-ttt", help="Run Tic-Tac-Toe evaluation runs")
    p_ttt.add_argument("--config", required=True)
    p_ttt.add_argument("--project-dir", default=None)
    p_ttt.add_argument("--server-dir", default=str(DEFAULT_TTT_DIR / "server"))
    p_ttt.add_argument("--main-class", default="Main")
    p_ttt.add_argument("--player", default=None)
    p_ttt.add_argument("--model", default=None)
    p_ttt.add_argument("--temperature", type=float, default=None)
    p_ttt.add_argument("--runs", type=int, default=5)
    p_ttt.add_argument("--timeout", type=float, default=45.0)
    p_ttt.add_argument("--proxy-port", type=int, default=8787)
    p_ttt.add_argument("--server-port", type=int, default=8080)
    p_ttt.add_argument("--proxy-mode", choices=["live", "replay"], default="live")
    p_ttt.add_argument("--replay-file", default=None)
    p_ttt.add_argument("--fault-mode", default=None)
    p_ttt.add_argument("--fault-calls", default="all")
    p_ttt.add_argument("--no-proxy", action="store_true")
    p_ttt.add_argument("--reuse-server", action="store_true")
    p_ttt.add_argument("--out", default=None)

    p_tw = sub.add_parser("run-tower", help="Run Towerworld evaluation runs via TowerHarness")
    p_tw.add_argument("--config", required=True)
    p_tw.add_argument("--project-dir", default=None)
    p_tw.add_argument("--task-id", default="tw-flat-01")
    p_tw.add_argument("--model", default=None)
    p_tw.add_argument("--temperature", type=float, default=None)
    p_tw.add_argument("--java-home", default=None)
    p_tw.add_argument("--rebuild", action="store_true")
    p_tw.add_argument("--show-gui", action="store_true")
    p_tw.add_argument("--runs", type=int, default=5)
    p_tw.add_argument("--timeout", type=float, default=45.0)
    p_tw.add_argument("--proxy-port", type=int, default=8787)
    p_tw.add_argument("--proxy-mode", choices=["live", "replay"], default="live")
    p_tw.add_argument("--replay-file", default=None)
    p_tw.add_argument("--fault-mode", default=None)
    p_tw.add_argument("--fault-calls", default="all")
    p_tw.add_argument("--wrap-json-fence", action="store_true")
    p_tw.add_argument("--no-proxy", action="store_true")
    p_tw.add_argument("--out", default=None)

    p_agg = sub.add_parser("aggregate", help="Aggregate JSONL result files into comparison tables")
    p_agg.add_argument("files", nargs="+")
    p_agg.add_argument("--latex", action="store_true")

    args = parser.parse_args()
    if args.command == "run-ttt":
        run_tic_tac_toe(args)
    elif args.command == "run-tower":
        run_towerworld(args)
    elif args.command == "aggregate":
        aggregate_results(args.files, latex=args.latex)


if __name__ == "__main__":
    main()
