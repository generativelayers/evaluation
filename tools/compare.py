#!/usr/bin/env python3
"""Play the original games with each unmodified original and with its GL version.

    python tools/compare.py ttt   --model gpt-4o-mini --runs 200
    python tools/compare.py tower --model gpt-4o-mini --runs 200

ttt:   whole games on the original game server: BasicPlayer (X) against the LLM player (O).
tower: the original task: build the tower a, b, c from three blocks on the table.

Every agent asks the LLM service itself, with the key in OPENAI_API_KEY or GEMINI_API_KEY. The agents
run from copies in .cache/, in which only the model is replaced (see MODEL_CHANGES). For gpt-4o-mini,
the model of the originals, nothing is replaced.

What the agents print is stored in results/, and the table is made from it. Finished runs are not
repeated: run the same command again to continue. Without --model, only the table is shown.
"""

import argparse
import json
import os
import re
import shutil
import socket
import subprocess
import sys
import time
from collections import Counter
from pathlib import Path
from statistics import mean, stdev

import psutil
import requests

from validators import evaluate_tower_response, evaluate_ttt_move

ROOT = Path(__file__).resolve().parent.parent
CASES = ROOT / "use-cases"
TTT = {"original": CASES / "tic-tac-toe/astra-langchain4j/2llms", "with GL": CASES / "tic-tac-toe/gl"}
TOWER = {"original": CASES / "towerworld/astra-langchain4j", "with GL": CASES / "towerworld/gl"}
TOWER_TASK = {"blocks": ["a", "b", "c"], "initial_on": {"a": "table", "b": "table", "c": "table"},
              "initial_holding": None, "target_tower": ["a", "b", "c"]}
MODELS = ["gpt-4o-mini", "gpt-5.4-mini", "gpt-6-luna", "gemini-2.5-flash-lite", "gemini-3.5-flash-lite"]
SERVICE_ERROR = re.compile(r"dev\.langchain4j\.exception\.\w+|HttpException|HTTP error \(\d+\)|\w*Timeout\w*Exception|"
                           r"UnknownHostException|ConnectException|GL_NO_CANDIDATE")


# What is replaced in the copy of each agent to use another model: file -> [(text, replacement)]
OPENAI_CHANGES = {
    ("ttt", "original"): {"DefensiveOpenAIPlayer": [
        ('OpenAIAgent::!initialize("../api.key");',
         'model.loadApiKeyFromFile("../api.key"); model.initialize("MODEL");')]},
    ("ttt", "with GL"): {"GLPlayer": [('"gpt-4o-mini"', '"MODEL"')]},
    ("tower", "original"): {"Main": [
        ('OpenAIAgent::!initialize("../api.key",[temperature(0.0)]);',
         'model.loadApiKeyFromFile("../api.key"); model.initialize("MODEL",[temperature(0.0)]);')]},
    ("tower", "with GL"): {"Main": [('"gpt-4o-mini"', '"MODEL"')]},
}
# The Gemini agents of the library cannot set the temperature, so the default of Gemini (1.0) applies
GEMINI_CHANGES = {
    ("ttt", "original"): {
        "Main": [('system.createAgent(o, "DefensiveOpenAIPlayer");', 'system.createAgent(o, "DefensiveGeminiPlayer");')],
        "DefensiveGeminiPlayer": [
            ('GeminiAgent::!initialize("../gem.key");',
             'model.loadApiKeyFromFile("../gem.key"); model.initialize("MODEL");')]},
    ("ttt", "with GL"): {"GLPlayer": [('"openai", "gpt-4o-mini"', '"gemini", "MODEL"')]},
    ("tower", "original"): {"Main": [
        ("import astra.langchain4j.OpenAIAgent;", "import astra.langchain4j.GeminiAgent;"),
        ("agent Main extends OpenAIAgent {", "agent Main extends GeminiAgent {"),
        ('OpenAIAgent::!initialize("../api.key",[temperature(0.0)]);',
         'model.loadApiKeyFromFile("../gem.key"); model.initialize("MODEL");')]},
    ("tower", "with GL"): {"Main": [('"openai", "gpt-4o-mini", "temperature=0.0"', '"gemini", "MODEL", "temperature=1.0"')]},
}


def copy_for(game, version, model):
    """A copy of the project of one version, in which only the model is replaced."""
    source = {"ttt": TTT, "tower": TOWER}[game][version]
    copy = ROOT / ".cache" / model / game / version.replace(" ", "-") / "project"
    shutil.rmtree(copy, ignore_errors=True)
    shutil.copytree(source, copy, ignore=shutil.ignore_patterns("target", "*.key"))
    if model != "gpt-4o-mini":
        changes = GEMINI_CHANGES if model.startswith("gemini") else OPENAI_CHANGES
        for name, replacements in changes[game, version].items():
            file = copy / f"src/main/astra/{name}.astra"
            text = file.read_text(encoding="utf-8")
            for old, new in replacements:
                if text.count(old) != 1:
                    raise SystemExit(f"{file}: expected once: {old}")
                text = text.replace(old, new.replace("MODEL", model))
            file.write_text(text, encoding="utf-8")
    return copy


def build(project, java_home=None):
    """Build a project with Maven and return its classpath."""
    cp_file = project / "target/classpath.txt"
    cp_file.parent.mkdir(exist_ok=True)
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


def run_agents(command, folder, log, finished=lambda out: False, silence=75):
    """Run the agents until they stop, finished(output) is true, or they print nothing new for a while."""
    with log.open("wb") as file:
        process = subprocess.Popen(command, cwd=folder, stdout=file, stderr=subprocess.STDOUT)
        start = changed = time.time()
        out, memory = "", 0
        while (process.poll() is None and not finished(out) and not SERVICE_ERROR.search(out)
               and time.time() - changed < silence):
            try:
                info = psutil.Process(process.pid).memory_info()
                memory = max(memory, getattr(info, "peak_wset", info.rss))  # Windows keeps the peak itself
            except psutil.Error:
                pass
            time.sleep(0.05)
            new = log.read_text(encoding="utf-8", errors="replace")
            if new != out:
                out, changed = new, time.time()
        seconds = changed - start if time.time() - changed >= silence else time.time() - start
        process.kill()
        process.wait()
    lines = [line for line in log.read_text(encoding="utf-8", errors="replace").splitlines()
             if line.strip() and not re.search(r"https?://|^WARNING|^SLF4J|^\s+at |^Note:", line)]
    return {"output": lines, "seconds": round(seconds, 2), "memory_mb": round(memory / 2**20)}


# --- Tic-Tac-Toe ---

def play_ttt(projects):
    """Returns a function that plays one whole game with one version, and one that stops the game server."""
    commands = {version: ["java", "-cp", build(project), "Main"] for version, project in projects.items()}
    server, home = CASES / "tic-tac-toe/astra-langchain4j/server", jdk17()
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        boards = f"http://127.0.0.1:{s.getsockname()[1]}/boards"
    process = subprocess.Popen([str(home / "bin/java"), "-cp", build(server, home), "tictactoe.Application",
                                f"--server.port={boards.split(':')[2].split('/')[0]}"],
                               stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)

    def board():
        return requests.get(f"{boards}/game1", timeout=5).json()["board"]  # Main always plays on the board game1

    def play(version):
        requests.post(boards, headers={"Slug": "game1"}, timeout=5)  # an empty board
        record = run_agents([*commands[version], boards], projects[version], projects[version] / "target/run.log",
                            lambda out: "FAILED:" in out or is_full(board()))
        return {**record, "board": board()}

    for _ in range(120):
        try:
            requests.get(boards, timeout=1).raise_for_status()
            return play, process.kill
        except requests.RequestException:
            time.sleep(0.25)
    process.kill()
    raise SystemExit("The Tic-Tac-Toe server did not start")


def is_full(board):
    return all(cell for row in board for cell in row)


def judge_ttt(record):
    """The answers of the LLM player in one game, as (kind, acted on, right if X and Y are swapped), and the result."""
    answers, board, out = [], None, "\n".join(record["output"])
    for line in (line[5:] for line in record["output"] if line.startswith("[p2] ")):
        if line.startswith("board: "):
            board, move = json.loads(line[7:])["board"], None
        elif re.match(r"(Selection|GL_MOVE): ", line) and move is None:
            move = tuple(int(n) for n in re.findall(r"-?\d+", line))
            if move != (-999, -999) and not is_full(board):  # no usable move, or X has filled the board
                kind = evaluate_ttt_move(board, "O", move)["reason"]
                answers.append([kind, True, evaluate_ttt_move(board, "O", move[::-1])["reason"] == "ok"])
    if "GL_REJECTED" in out and answers and "GL_MOVE: (-999/-999)" not in out:
        answers[-1][1] = False
    final = record["board"]
    lines = [*final, *zip(*final), [final[i][i] for i in range(3)], [final[i][2 - i] for i in range(3)]]
    for token, result in (("O", "won"), ("X", "lost")):
        if any(all(cell == token for cell in line) for line in lines):
            return answers, result
    return answers, "draw" if is_full(final) else "stopped"


# --- Towerworld ---

def play_tower(projects):
    home, commands = jdk17(), {}
    for version, project in projects.items():
        cp, harness = build(project, home), project / "target/harness"
        harness.mkdir(exist_ok=True)
        subprocess.run([home / "bin/javac", "-cp", cp, "-d", harness, ROOT / "tools/TowerHarness.java"], check=True)
        commands[version] = [str(home / "bin/java"), "-Dtower.blocks=3", "-Dtower.timeoutMs=30000",
                             "-cp", f"{harness}{os.pathsep}{cp}", "TowerHarness"]
    return (lambda version: run_agents(commands[version], projects[version] / "target",
                                       projects[version] / "target/run.log")), lambda: None


def judge_tower(record):
    out = "\n".join(record["output"])
    reply = re.search(r"^\[main\] (.*?)(?=^\[main\]|^\[EVAL|\Z)", out, re.S | re.M)  # both versions print the reply first
    checked = evaluate_tower_response(TOWER_TASK, reply.group(1) if reply else "")
    acted_on = "[main] action:" in out
    kind = "ok" if checked["goal_achieved"] else checked["first_error_reason"] or "wrong tower"
    state = re.findall(r"\[EVAL_FINAL_STATE\] (.*)", out)
    built = bool(state) and json.loads(state[-1])["on"] == {"a": "table", "b": "a", "c": "b"}
    answers = [[kind, acted_on, False]] if acted_on or "GL_REJECTED" in out else []
    return answers, "built" if built else "not built"


# --- Both ---

def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("game", choices=["ttt", "tower"])
    parser.add_argument("--model", choices=MODELS)
    parser.add_argument("--runs", type=int, default=200)
    args = parser.parse_args()
    sys.stdout.reconfigure(encoding="utf-8")
    if args.model:
        play_all(args.game, args.model, args.runs)
    show(args.game, [r for model in MODELS for r in stored(args.game, model)])


def results(game, model):
    return ROOT / f"results/{game}_{model}.jsonl"


def stored(game, model):
    path = results(game, model)
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()] if path.exists() else []


def play_all(game, model, runs):
    done = {(r["version"], r["run"]) for r in stored(game, model) if "service_error" not in r}
    todo = [(version, run) for run in range(1, runs + 1) for version in TTT if (version, run) not in done]
    if not todo:
        return
    variable, key_name = ("GEMINI_API_KEY", "gem.key") if model.startswith("gemini") else ("OPENAI_API_KEY", "api.key")
    if not os.environ.get(variable):
        raise SystemExit(f"{variable} is not set")
    projects, errors = {version: copy_for(game, version, model) for version in TTT}, 0
    play, stop = (play_ttt if game == "ttt" else play_tower)(projects)
    original = projects["original"]
    key_file = (original.parent if game == "ttt" else original) / key_name  # the originals read the key from here
    results(game, model).parent.mkdir(exist_ok=True)
    try:
        key_file.write_text(os.environ[variable].strip(), encoding="utf-8")
        while todo:
            version, run = todo[0]
            record = {"model": model, "version": version, "run": run, "date": time.strftime("%Y-%m-%d"), **play(version)}
            error = SERVICE_ERROR.search("\n".join(record["output"]))
            if error:  # the LLM service did not answer, so this says nothing about the agents: note it, and play again
                record = {"model": model, "version": version, "run": run, "service_error": error.group()}
                errors += 1
            else:
                todo, errors = todo[1:], 0
            with results(game, model).open("a", encoding="utf-8") as file:
                file.write(json.dumps(record) + "\n")
            print(f"{model} run {run} {version}: {record.get('service_error', 'done')}", flush=True)
            if errors == 3:
                raise SystemExit("The LLM service failed three times in a row. Run the same command again to continue.")
    finally:
        stop()
        key_file.unlink(missing_ok=True)


def show(game, records):
    judge, endings = {"ttt": (judge_ttt, ["won", "draw", "lost", "stopped"]),
                      "tower": (judge_tower, ["built", "not built"])}[game]
    print("\n| Model | Version | Runs | Right, acted on | Right, rejected | Wrong, acted on | Wrong, rejected | "
          + " | ".join(e.capitalize() for e in endings) + " | Time (s) | Peak memory (MB) |")
    print("|---|---|" + "---:|" * (7 + len(endings)))
    details = []
    for model, version in ((m, v) for m in MODELS for v in TTT):
        mine = [r for r in records if (r["model"], r["version"]) == (model, version)]
        rows = [r for r in mine if "service_error" not in r]
        if not rows:
            continue
        judged = [judge(r) for r in rows]
        answers = [a for found, _ in judged for a in found]
        count = Counter((kind == "ok", acted) for kind, acted, _ in answers)
        cells = [len(rows), count[True, True], count[True, False], count[False, True], count[False, False]]
        cells += [sum(end == e for _, end in judged) for e in endings]
        for field in ("seconds", "memory_mb"):
            values = [r[field] for r in rows]
            cells.append(f"{mean(values):.2f} ± {stdev(values) if len(values) > 1 else 0:.2f}")
        print(f"| {model} | {version} | " + " | ".join(map(str, cells)) + " |")
        wrong = [a for a in answers if a[0] != "ok"]
        details.append(f"{model}, {version}: wrong answers {dict(Counter(kind for kind, _, _ in wrong))}"
                       + (f", right if X and Y are swapped: {sum(s for _, _, s in wrong)}" if game == "ttt" else "")
                       + f", runs repeated because the LLM service did not answer: {len(mine) - len(rows)}")
    print("\n" + "\n".join(details))


if __name__ == "__main__":
    main()
