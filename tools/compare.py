#!/usr/bin/env python3
"""Run each original and its GL version side by side on the same tasks.

Each version asks the LLM itself. All answers are stored in results/, so that a finished
comparison can be shown again without the LLM.

    python tools/compare.py ttt   --runs 5
    python tools/compare.py tower --runs 5
"""

import argparse
import json
import os
import subprocess
import sys
import tempfile
import threading
import time
from collections import Counter
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from statistics import mean, stdev

import psutil
import requests

from validators import evaluate_tower_response, evaluate_ttt_move, extract_ttt_move

ROOT = Path(__file__).resolve().parent.parent
CASES = ROOT / "use-cases"


class Answers:
    """The LLM answers, stored by version, task, run and question."""

    def __init__(self, path, args):
        self.path, self.args, self.stored = path, args, {}
        if path.exists():
            for line in path.read_text(encoding="utf-8").splitlines():
                rec = json.loads(line)
                self.stored[rec["version"], rec["task"], rec["run"], rec["question"]] = rec["answer"]

    def get(self, key, body):
        if key not in self.stored:
            api_key = os.environ.get(self.args.key_env, "")
            if not api_key:
                raise RuntimeError(f"no stored answer for {key} and {self.args.key_env} is not set")
            reply = requests.post(self.args.endpoint, json={**body, "model": self.args.model},
                                  headers={"Authorization": f"Bearer {api_key}"}, timeout=60)
            reply.raise_for_status()
            self.stored[key] = reply.json()["choices"][0]["message"]["content"]
            self.path.parent.mkdir(parents=True, exist_ok=True)
            with self.path.open("a", encoding="utf-8") as fh:
                fh.write(json.dumps(dict(zip(("version", "task", "run", "question"), key), answer=self.stored[key],
                                         model=self.args.model)) + "\n")
        return self.stored[key]


class Server(ThreadingHTTPServer):
    """Stands in for the LLM service and for the Tic-Tac-Toe board server during one run."""

    def __init__(self, answers):
        super().__init__(("127.0.0.1", 0), Handler)
        self.answers, self.url = answers, f"http://127.0.0.1:{self.server_port}"
        threading.Thread(target=self.serve_forever, daemon=True).start()

    def handle_error(self, request, client_address):
        pass  # the agents are stopped while they still have connections open

    def start_run(self, version, task, run, board=None):
        self.key, self.board = (version, task, run), board
        self.move, self.error, self.llm_seconds = None, None, 0.0


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def reply(self, status, body="", **headers):
        data = body.encode()
        self.send_response(status)
        for name, value in {"Content-Type": "application/json", "Content-Length": len(data), **headers}.items():
            self.send_header(name, str(value))
        self.end_headers()
        self.wfile.write(data)

    def body(self):
        return self.rfile.read(int(self.headers.get("Content-Length", 0))).decode()

    def do_POST(self):
        s, body = self.server, self.body()
        if self.path == "/boards":
            return self.reply(201, "{}", Location=f"{s.url}/boards/game1")
        request = json.loads(body)
        prompt = json.dumps(request["messages"])
        question = "loosable" if "Can I lose" in prompt else "move" if "tic-tac-toe" in prompt else "plan"
        asked = time.time()
        try:
            text = s.answers.get((*s.key, question), request)
            s.llm_seconds += time.time() - asked
        except Exception as e:
            s.error = str(e)
            return self.reply(400, json.dumps({"error": {"message": "no answer"}}))
        message = {"role": "assistant", "content": text}
        self.reply(200, json.dumps({"id": "1", "object": "chat.completion", "created": 0, "model": "local",
                                    "choices": [{"index": 0, "message": message, "finish_reason": "stop"}],
                                    "usage": {"prompt_tokens": 0, "completion_tokens": 0, "total_tokens": 0}}))

    def do_GET(self):
        self.reply(200, json.dumps({"board": self.server.board}))

    def do_PUT(self):
        # X always moves first. Its move is ignored, so that O decides on the board of the task.
        if self.body() == "O":
            self.server.move = [int(n) for n in self.path.split("/")[-2:]]
        self.reply(204)


def run_agents(server, cmd, cwd, timeout):
    """Run the agents until O has moved, they stop by themselves, or the time is up.

    Returns their output, the seconds they took without waiting for the LLM, and their peak memory in MB.
    """
    env = {**os.environ, "OPENAI_API_KEY": "local", "GROQ_API_KEY": "local"}
    with tempfile.TemporaryFile() as out:
        proc = subprocess.Popen(cmd, cwd=cwd, env=env, stdout=out, stderr=subprocess.STDOUT)
        start, memory = time.time(), 0
        end = start + timeout
        while proc.poll() is None and server.move is None and server.error is None and time.time() < end:
            memory = max(memory, peak_memory(proc.pid))
            time.sleep(0.02)
        seconds = time.time() - start - server.llm_seconds
        proc.kill()
        proc.wait()
        out.seek(0)
        text = out.read().decode("utf-8", errors="replace")
    if server.error:
        raise SystemExit(f"LLM error: {server.error}")
    return text, seconds, memory / 2**20


def peak_memory(pid):
    try:
        info = psutil.Process(pid).memory_info()
        return getattr(info, "peak_wset", info.rss)  # Windows keeps the peak itself
    except psutil.Error:
        return 0


def cache(project):
    folder = ROOT / ".cache" / "_".join(project.relative_to(ROOT).parts)
    folder.mkdir(parents=True, exist_ok=True)
    return folder


def build(project, java_home=None):
    """Build a project with Maven and return its classpath."""
    cp_file = cache(project) / "classpath.txt"
    goals = ["compile", "dependency:build-classpath", f"-Dmdep.outputFile={cp_file}"]
    env = dict(os.environ)
    if java_home:
        goals.insert(1, "dependency:copy-dependencies")  # Towerworld loads its environment from target/dependency
        env["JAVA_HOME"] = str(java_home)
    subprocess.run(["mvn", "-q", "-f", str(project / "pom.xml"), *goals], check=True, env=env, shell=os.name == "nt")
    return f"{project / 'target/classes'}{os.pathsep}{cp_file.read_text(encoding='utf-8').strip()}"


def jdk17():
    """Towerworld (ASTRA 2.0.6) needs JDK 17: from JDK17_HOME, or the usual Windows folders."""
    if os.environ.get("JDK17_HOME"):
        return Path(os.environ["JDK17_HOME"])
    for root in ("C:/Program Files/Java", "C:/Program Files/Eclipse Adoptium"):
        for home in sorted(Path(root).glob("jdk-17*"), reverse=True):
            return home
    raise SystemExit("JDK 17 not found: set JDK17_HOME")


def llm_props(server):
    return [f"-Dgroq.baseUrl={server.url}/v1", f"-Dgl.endpoint={server.url}/v1/chat/completions"]


def ttt(server, runs, only):
    tasks = json.loads((ROOT / "benchmark/tic_tac_toe_tasks.json").read_text(encoding="utf-8"))["board_tasks"]
    versions = {"without GL": CASES / "tic-tac-toe/astra-langchain4j/2llms", "with GL": CASES / "tic-tac-toe/gl"}
    cps = {name: build(path) for name, path in versions.items()}
    for task in (t for t in tasks if not only or t["id"] in only):
        for run in range(1, runs + 1):
            for name, path in versions.items():
                server.start_run(name, task["id"], run, task["board"])
                out, *cost = run_agents(server, ["java", *llm_props(server), "-cp", cps[name], "Main",
                                          f"{server.url}/boards"], path, 15)
                said = extract_ttt_move(server.answers.stored.get((name, task["id"], run, "move"), ""))
                kind = {"ok": "good", "missed_block": "missed block", "missed_win": "missed win"}.get(
                    evaluate_ttt_move(task["board"], "O", said)["reason"], "illegal")
                yield name, task["id"], run, kind, "played" if server.move else outcome(out), cost


def tower(server, runs, only):
    tasks = json.loads((ROOT / "benchmark/towerworld_tasks.json").read_text(encoding="utf-8"))["tasks"]
    task = next(t for t in tasks if t["id"] == "tw-flat-01")  # the tower that the original builds
    versions = {"without GL": CASES / "towerworld/astra-langchain4j", "with GL": CASES / "towerworld/gl"}
    home = jdk17()
    cps = {}
    for name, path in versions.items():
        cp, harness = build(path, home), cache(path) / "harness"
        harness.mkdir(exist_ok=True)
        subprocess.run([home / "bin/javac", "-cp", cp, "-d", harness, ROOT / "tools/TowerHarness.java"], check=True)
        cps[name] = f"{harness}{os.pathsep}{cp}"
    for run in range(1, runs + 1):
        for name, path in versions.items():
            server.start_run(name, task["id"], run)
            out, *cost = run_agents(server, [str(home / "bin/java"), *llm_props(server), "-Dtower.blocks=3", "-Dtower.timeoutMs=30000",
                                      "-cp", cps[name], "TowerHarness"], path / "target", 45)
            said = evaluate_tower_response(task, server.answers.stored.get((name, task["id"], run, "plan"), ""))
            started = "[main] action:" in out
            yield (name, task["id"], run, "good" if said["goal_achieved"] else "bad plan",
                   "played" if started else outcome(out), cost)


def outcome(out):
    return "rejected" if "GL_REJECTED" in out else "stuck"


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("game", choices=["ttt", "tower"])
    parser.add_argument("--runs", type=int, default=1)
    parser.add_argument("--tasks", nargs="*", help="only these Tic-Tac-Toe boards")
    parser.add_argument("--answers", type=Path, help="file with the LLM answers (default: results/<game>_answers.jsonl)")
    parser.add_argument("--model", default="openai/gpt-oss-120b")
    parser.add_argument("--endpoint", default="https://api.groq.com/openai/v1/chat/completions")
    parser.add_argument("--key-env", default="GROQ_API_KEY", help="environment variable that holds the API key")
    args = parser.parse_args()
    sys.stdout.reconfigure(encoding="utf-8")

    server = Server(Answers(args.answers or ROOT / f"results/{args.game}_answers.jsonl", args))
    count, costs = Counter(), {"without GL": [], "with GL": []}
    for name, task, run, kind, result, cost in {"ttt": ttt, "tower": tower}[args.game](server, args.runs, args.tasks):
        count[kind, name, result] += 1
        if result == "played":  # the other runs only end when the time is up
            costs[name].append(cost)
        print(f"{task} run {run} {name}: {kind} {result}", flush=True)

    word = "Played" if args.game == "ttt" else "Executed"
    print(f"\n| LLM answer | Version | {word} | Rejected | Stuck |\n|---|---|---:|---:|---:|")
    for kind in sorted({k for k, _, _ in count}):
        for name in ("without GL", "with GL"):
            print(f"| {kind} | {name} | " + " | ".join(
                str(count[kind, name, r]) for r in ("played", "rejected", "stuck")) + " |")

    print(f"\n| Version | Runs {word.lower()} | Time without the LLM (s) | Peak memory (MB) |\n|---|---:|---:|---:|")
    for name, rows in costs.items():
        print(f"| {name} | {len(rows)} | " + " | ".join(
            f"{mean(v):.2f} ± {stdev(v) if len(v) > 1 else 0:.2f}" for v in zip(*rows)) + " |")


if __name__ == "__main__":
    main()
