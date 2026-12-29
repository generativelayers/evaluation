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
import tempfile
import threading
import time
from collections import Counter
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import requests

import measure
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
        self.move, self.error = None, None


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
        try:
            text = s.answers.get((*s.key, question), request)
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
    """Run the agents until O has moved, they stop by themselves, or the time is up."""
    env = {**os.environ, "OPENAI_API_KEY": "local"}
    with tempfile.TemporaryFile() as out:
        proc = subprocess.Popen(cmd, cwd=cwd, env=env, stdout=out, stderr=subprocess.STDOUT)
        end = time.time() + timeout
        while proc.poll() is None and server.move is None and server.error is None and time.time() < end:
            time.sleep(0.02)
        proc.kill()
        proc.wait()
        out.seek(0)
        text = out.read().decode("utf-8", errors="replace")
    if server.error:
        raise SystemExit(f"LLM error: {server.error}")
    return text


def classpath(project, java_home, javac):
    """The project's classpath with the redirected OpenAI module in front."""
    cp = measure.build_maven_classpath(project, force=True, java_home=java_home, copy_deps=java_home is not None)
    out = measure._cache_dir_for(project) / "redirect"
    out.mkdir(exist_ok=True)
    subprocess.run([javac, "-nowarn", "-cp", cp, "-d", str(out),
                    str(ROOT / "tools/redirect/astra/langchain4j/OpenAI.java")], check=True)
    return f"{out}{os.pathsep}{cp}"


def llm_props(server):
    return [f"-Dopenai.baseUrl={server.url}/v1", f"-Dgl.endpoint={server.url}/v1/chat/completions"]


def ttt(server, runs, only):
    tasks = json.loads((ROOT / "benchmark/tic_tac_toe_tasks.json").read_text(encoding="utf-8"))["board_tasks"]
    versions = {"without GL": CASES / "tic-tac-toe/astra-langchain4j/2llms", "with GL": CASES / "tic-tac-toe/gl"}
    cps = {name: classpath(path, None, "javac") for name, path in versions.items()}
    for task in (t for t in tasks if not only or t["id"] in only):
        for run in range(1, runs + 1):
            for name, path in versions.items():
                server.start_run(name, task["id"], run, task["board"])
                out = run_agents(server, ["java", *llm_props(server), "-cp", cps[name], "Main",
                                          f"{server.url}/boards"], path, 15)
                said = extract_ttt_move(server.answers.stored.get((name, task["id"], run, "move"), ""))
                kind = {"ok": "good", "missed_block": "missed block", "missed_win": "missed win"}.get(
                    evaluate_ttt_move(task["board"], "O", said)["reason"], "illegal")
                yield name, task["id"], run, kind, "played" if server.move else outcome(out)


def tower(server, runs, only):
    tasks = json.loads((ROOT / "benchmark/towerworld_tasks.json").read_text(encoding="utf-8"))["tasks"]
    task = next(t for t in tasks if t["id"] == "tw-flat-01")  # the tower that the original builds
    versions = {"without GL": CASES / "towerworld/astra-langchain4j", "with GL": CASES / "towerworld/gl"}
    home, java, javac = measure.resolve_java_tools(versions["with GL"])
    cps = {}
    for name, path in versions.items():
        cp = classpath(path, home, javac)
        cps[name] = f"{measure.compile_tower_harness(path, cp, javac)}{os.pathsep}{cp}"
    for run in range(1, runs + 1):
        for name, path in versions.items():
            server.start_run(name, task["id"], run)
            out = run_agents(server, [java, *llm_props(server), "-Dtower.blocks=3", "-Dtower.timeoutMs=30000",
                                      "-cp", cps[name], "TowerHarness"], path / "target", 45)
            said = evaluate_tower_response(task, server.answers.stored.get((name, task["id"], run, "plan"), ""))
            started = bool(measure.parse_tower_stdout(out)[0])
            yield (name, task["id"], run, "good" if said["goal_achieved"] else "bad plan",
                   "played" if started else outcome(out))


def outcome(out):
    return "rejected" if "GL_REJECTED" in out else "stuck"


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("game", choices=["ttt", "tower"])
    parser.add_argument("--runs", type=int, default=1)
    parser.add_argument("--tasks", nargs="*", help="only these Tic-Tac-Toe boards")
    parser.add_argument("--answers", type=Path, help="file with the LLM answers (default: results/<game>_answers.jsonl)")
    parser.add_argument("--model", default="gpt-4o-mini")
    parser.add_argument("--endpoint", default="https://api.openai.com/v1/chat/completions")
    parser.add_argument("--key-env", default="OPENAI_API_KEY", help="environment variable that holds the API key")
    args = parser.parse_args()

    server = Server(Answers(args.answers or ROOT / f"results/{args.game}_answers.jsonl", args))
    count = Counter()
    for name, task, run, kind, result in {"ttt": ttt, "tower": tower}[args.game](server, args.runs, args.tasks):
        count[kind, name, result] += 1
        print(f"{task} run {run} {name}: {kind} {result}", flush=True)

    word = "Played" if args.game == "ttt" else "Executed"
    print(f"\n| LLM answer | Version | {word} | Rejected | Stuck |\n|---|---|---:|---:|---:|")
    for kind in sorted({k for k, _, _ in count}):
        for name in ("without GL", "with GL"):
            print(f"| {kind} | {name} | " + " | ".join(
                str(count[kind, name, r]) for r in ("played", "rejected", "stuck")) + " |")


if __name__ == "__main__":
    main()
