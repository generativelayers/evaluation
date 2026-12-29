#!/usr/bin/env python3
"""Play the original games with each original and with its GL version.

    python tools/compare.py ttt   --runs 10
    python tools/compare.py tower --runs 10

ttt:   whole games on the original game server: BasicPlayer (X) against the LLM player (O).
tower: the original task: build the tower a, b, c from three blocks on the table.

Each version asks the LLM itself. This script passes the calls on to the LLM service and stores
the answers in results/, so that finished runs can be shown again without the LLM.
"""

import argparse
import json
import os
import socket
import subprocess
import sys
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
TTT = {"original": CASES / "tic-tac-toe/astra-langchain4j/2llms", "with GL": CASES / "tic-tac-toe/gl"}
TOWER = {"original": CASES / "towerworld/astra-langchain4j", "with GL": CASES / "towerworld/gl"}
TOWER_TASK = {"blocks": ["a", "b", "c"], "initial_on": {"a": "table", "b": "table", "c": "table"},
              "initial_holding": None, "target_tower": ["a", "b", "c"]}


class Recorder(ThreadingHTTPServer):
    """Passes the LLM calls of the agents on to the LLM service, and stores the answers."""

    def __init__(self, path, args):
        super().__init__(("127.0.0.1", 0), Handler)
        self.path, self.args, self.stored = path, args, {}
        self.url = f"http://127.0.0.1:{self.server_port}/v1"
        if path.exists():
            for line in path.read_text(encoding="utf-8").splitlines():
                record = json.loads(line)
                self.stored[record["version"], record["run"], record["question"]] = record
        threading.Thread(target=self.serve_forever, daemon=True).start()

    def handle_error(self, request, client_address):
        pass  # the agents are stopped while they still have connections open

    def start_run(self, version, run, board_url=None):
        self.version, self.run, self.board_url = version, run, board_url
        self.asked, self.error, self.llm_seconds = [], None, 0.0

    def ask(self, request):
        """The answer to one LLM call: the stored one, or else a new one from the LLM service."""
        prompt = json.dumps(request["messages"])
        kind = "loosable" if "Can I lose" in prompt else "move" if "tic-tac-toe" in prompt else "plan"
        question = f"{kind} {1 + sum(r['question'].startswith(kind) for r in self.asked)}"
        record = self.stored.get((self.version, self.run, question))
        if record is None:
            record = {"version": self.version, "run": self.run, "question": question}
            if self.board_url:
                record["board"] = requests.get(self.board_url, timeout=5).json()["board"]
                if is_full(record["board"]):
                    return None  # the game is over, but the player asks before it notices
            record |= {"answer": self.call_llm(request), "model": self.args.model}
            self.stored[self.version, self.run, question] = record
            self.path.parent.mkdir(parents=True, exist_ok=True)
            with self.path.open("a", encoding="utf-8") as file:
                file.write(json.dumps(record) + "\n")
        self.asked.append(record)
        return record["answer"]

    def call_llm(self, request):
        key = os.environ.get("GROQ_API_KEY")
        if not key:
            raise RuntimeError("GROQ_API_KEY is not set")
        for _ in range(3):
            reply = requests.post(self.args.endpoint, json={**request, "model": self.args.model},
                                  headers={"Authorization": f"Bearer {key}"}, timeout=60)
            if reply.status_code != 429:
                break
            time.sleep(min(float(reply.headers.get("retry-after", 5)) + 1, 15))  # the free limit per minute
        reply.raise_for_status()
        return reply.json()["choices"][0]["message"]["content"]


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def do_POST(self):
        recorder, start = self.server, time.time()
        request = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        try:
            message, status = {"role": "assistant", "content": recorder.ask(request) or ""}, 200
            body = {"id": "1", "object": "chat.completion", "created": 0, "model": recorder.args.model,
                    "choices": [{"index": 0, "message": message, "finish_reason": "stop"}],
                    "usage": {"prompt_tokens": 0, "completion_tokens": 0, "total_tokens": 0}}
        except Exception as error:
            recorder.error, status, body = str(error), 400, {"error": {"message": "no answer"}}
        recorder.llm_seconds += time.time() - start
        data = json.dumps(body).encode()
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)


def is_full(board):
    return all(cell for row in board for cell in row)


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


def run_agents(recorder, command, project, timeout, finished):
    """Run the agents until they stop, or finished(output) is true, or the time without the LLM is up.

    Returns their output, the seconds they took without waiting for the LLM, and their peak memory in MB.
    """
    log = cache(project) / f"run-{recorder.run}.log"
    command = [command[0], f"-Dgroq.baseUrl={recorder.url}", f"-Dgl.endpoint={recorder.url}/chat/completions",
               *command[1:]]
    with log.open("wb") as out:
        process = subprocess.Popen(command, cwd=project / "target", env={**os.environ, "GROQ_API_KEY": "local"},
                                   stdout=out, stderr=subprocess.STDOUT)
        start, memory, seconds = time.time(), 0, 0
        while process.poll() is None and not recorder.error and seconds < timeout and not finished(
                log.read_text(encoding="utf-8", errors="replace")):
            memory = max(memory, peak_memory(process.pid))
            time.sleep(0.05)
            seconds = time.time() - start - recorder.llm_seconds
        process.kill()
        process.wait()
    if recorder.error:
        raise SystemExit(f"LLM error: {recorder.error}\nRun the same command again to continue.")
    return log.read_text(encoding="utf-8", errors="replace"), seconds, memory / 2**20


def peak_memory(pid):
    try:
        info = psutil.Process(pid).memory_info()
        return getattr(info, "peak_wset", info.rss)  # Windows keeps the peak itself
    except psutil.Error:
        return 0


def start_game_server():
    """Start the original Tic-Tac-Toe server, and return its process and the address of its boards."""
    project, home = CASES / "tic-tac-toe/astra-langchain4j/server", jdk17()
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        port = s.getsockname()[1]
    process = subprocess.Popen([str(home / "bin/java"), "-cp", build(project, home), "tictactoe.Application",
                                f"--server.port={port}"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    for _ in range(120):
        try:
            requests.get(f"http://127.0.0.1:{port}/boards", timeout=1).raise_for_status()
            return process, f"http://127.0.0.1:{port}/boards"
        except requests.RequestException:
            time.sleep(0.25)
    process.kill()
    raise SystemExit("The Tic-Tac-Toe server did not start")


def ttt(recorder, runs):
    cps = {version: build(project) for version, project in TTT.items()}
    server, boards = start_game_server()
    board_url = f"{boards}/game1"  # Main always plays on the board game1

    def full():
        reply = requests.get(board_url, timeout=5)
        return is_full(reply.json()["board"])

    try:
        for run in range(1, runs + 1):
            for version, project in TTT.items():
                requests.post(boards, headers={"Slug": "game1"}, timeout=5)  # an empty board
                recorder.start_run(version, run, board_url)
                out, *cost = run_agents(recorder, ["java", "-cp", cps[version], "Main", boards], project, 30,
                                        lambda out: "FAILED:" in out or full())
                answers = []
                for record in (r for r in recorder.asked if r["question"].startswith("move")):
                    move = extract_ttt_move(record["answer"])
                    reason = evaluate_ttt_move(record["board"], "O", move)["reason"]
                    answers.append((reason == "ok", f"{move} {reason}"))
                final = requests.get(board_url, timeout=5).json()["board"]
                yield version, run, answers, "GL_REJECTED" in out, ttt_result(final, out), cost
    finally:
        server.kill()


def ttt_result(board, out):
    lines = [*board, *zip(*board), [board[i][i] for i in range(3)], [board[i][2 - i] for i in range(3)]]
    for token, result in (("O", "won"), ("X", "lost")):
        if any(all(cell == token for cell in line) for line in lines):
            return result
    return "draw" if is_full(board) else "stopped"


def tower(recorder, runs):
    home, cps = jdk17(), {}
    for version, project in TOWER.items():
        cp, harness = build(project, home), cache(project) / "harness"
        harness.mkdir(exist_ok=True)
        subprocess.run([home / "bin/javac", "-cp", cp, "-d", harness, ROOT / "tools/TowerHarness.java"], check=True)
        cps[version] = f"{harness}{os.pathsep}{cp}"
    for run in range(1, runs + 1):
        for version, project in TOWER.items():
            recorder.start_run(version, run)
            out, *cost = run_agents(recorder, [str(home / "bin/java"), "-Dtower.blocks=3", "-Dtower.timeoutMs=30000",
                                               "-cp", cps[version], "TowerHarness"], project, 45, lambda out: False)
            answers = []
            for record in recorder.asked:
                checked = evaluate_tower_response(TOWER_TASK, record["answer"])
                answers.append((checked["goal_achieved"], checked["first_error_reason"] or "ok"))
            state = [json.loads(line.split("]", 1)[1]) for line in out.splitlines() if "[EVAL_FINAL_STATE]" in line]
            built = bool(state) and state[-1]["on"] == {"a": "table", "b": "a", "c": "b"}
            yield version, run, answers, "GL_REJECTED" in out, "built" if built else "not built", cost


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("game", choices=["ttt", "tower"])
    parser.add_argument("--runs", type=int, default=1)
    parser.add_argument("--model", default="openai/gpt-oss-120b")
    parser.add_argument("--endpoint", default="https://api.groq.com/openai/v1/chat/completions")
    args = parser.parse_args()
    sys.stdout.reconfigure(encoding="utf-8")

    play, results = {"ttt": (ttt, ["won", "draw", "lost", "stopped"]), "tower": (tower, ["built", "not built"])}[args.game]
    recorder = Recorder(ROOT / f"results/{args.game}_answers.jsonl", args)
    count, costs = Counter(), {"original": [], "with GL": []}
    for version, run, answers, rejected, result, cost in play(recorder, args.runs):
        for i, (right, reason) in enumerate(answers):
            acted_on = not (rejected and i == len(answers) - 1)  # the agent stops after a rejection
            count[version, right, acted_on] += 1
            print(f"run {run} {version}: {reason}, {'acted on' if acted_on else 'rejected'}")
        count[version, result] += 1
        costs[version].append(cost)
        print(f"run {run} {version}: {result}", flush=True)

    print("\n| Version | Right answers acted on | Right answers rejected | Wrong answers acted on | Wrong answers rejected | "
          + " | ".join(r.capitalize() for r in results) + " | Time without the LLM (s) | Peak memory (MB) |")
    print("|---|" + "---:|" * (6 + len(results)))
    for version, rows in costs.items():
        cells = [count[version, right, acted] for right in (True, False) for acted in (True, False)]
        cells += [count[version, r] for r in results]
        cells += [f"{mean(v):.2f} ± {stdev(v) if len(v) > 1 else 0:.2f}" for v in zip(*rows)]
        print(f"| {version} | " + " | ".join(map(str, cells)) + " |")


if __name__ == "__main__":
    main()
