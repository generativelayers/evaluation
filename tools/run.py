"""Play the two games with every version, and save everything.

    .venv\\Scripts\\python run.py ttt   gpt-4o-mini --runs 200
    .venv\\Scripts\\python run.py tower gpt-4o-mini --runs 200

The agents run from copies in .work/. In the copy, only the // of the model lines is moved, as the READMEs say.
Every agent asks the LLM itself, with the key in OPENAI_API_KEY or GEMINI_API_KEY.
Each finished run is one line in results/. Finished runs are not repeated: use the same command to continue.

--test: no real LLM and no key. record.py answers, and the lines go to test/, never to results/.
"""

import argparse
import json
import os
import re
import shutil
import socket
import subprocess
import threading
import time
from pathlib import Path

import psutil
import requests

HERE = Path(__file__).resolve().parent
CASES = HERE.parent / "use-cases"
MODELS = ["gpt-4o-mini", "gpt-5.4-mini", "gemini-2.5-flash-lite", "gemini-3.5-flash-lite"]


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("game", choices=["ttt", "tower"])
    parser.add_argument("model", choices=MODELS)
    parser.add_argument("--runs", type=int, default=200)
    parser.add_argument("--test", action="store_true")
    args = parser.parse_args()
    game = Ttt if args.game == "ttt" else Tower
    gemini = args.model.startswith("gemini")
    variable = "GEMINI_API_KEY" if gemini else "OPENAI_API_KEY"
    key = "test" if args.test else os.environ.get(variable, "").strip()
    if not key:
        raise SystemExit(f"{variable} is not set")

    results = HERE / ("test" if args.test else "results") / f"{args.game}_{args.model}.jsonl"
    results.parent.mkdir(exist_ok=True)
    lines = results.read_text(encoding="utf-8").splitlines() if results.exists() else []
    done = {(r["version"], r["run"]) for r in map(json.loads, lines) if not r["service_error"]}
    # version 1, 2, 3, then again: so a slow hour of the service hits all versions the same
    todo = [(v, n) for n in range(1, args.runs + 1) for v in game.sources if (v, n) not in done]

    work = HERE / ".work" / f"{args.game}_{args.model}{'_test' if args.test else ''}"
    shutil.rmtree(work, ignore_errors=True)
    work.mkdir(parents=True)
    started, errors = [], 0
    try:
        java, calls = start_recorder(work, args.test, started)
        env = {**os.environ, variable: key}
        play = game(work, args.model, java, calls, env, started)
        for version in game.sources:
            (play.projects[version] / ("gem.key" if gemini else "api.key")).write_text(key, encoding="utf-8")
        while todo:
            version, n = todo[0]
            record = {"game": args.game, "model": args.model, "version": version, "run": n,
                      "date": time.strftime("%Y-%m-%d %H:%M"), **play(version)}
            # The service did not answer: this says nothing about the agents, so note it and play again
            record["service_error"] = record.pop("hung") or not record["calls"] or record["calls"][-1]["status"] != 200
            with results.open("a", encoding="utf-8") as file:
                file.write(json.dumps(record) + "\n")
            print(f"{args.model} run {n} {version}: {'SERVICE ERROR' if record['service_error'] else 'done'}, "
                  f"{len(record['calls'])} LLM calls, {record['seconds']} s", flush=True)
            errors = errors + 1 if record["service_error"] else 0
            if errors == 3:
                raise SystemExit("The LLM service failed three times in a row. Use the same command to continue.")
            if not errors:
                todo.pop(0)
    finally:
        for process in started:
            stop(process)
        for file in work.rglob("*.key"):
            file.unlink()


def stop(process):
    try:
        for child in psutil.Process(process.pid).children(recursive=True):
            child.kill()
        process.kill()
        process.wait()
    except psutil.Error:
        pass


def free_port():
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def jdk17():
    """The same Java for all versions: from JDK17_HOME, or the usual Windows folders."""
    homes = [Path(os.environ["JDK17_HOME"])] if "JDK17_HOME" in os.environ else [
        home for root in ("C:/Program Files/Java", "C:/Program Files/Eclipse Adoptium") for home in Path(root).glob("jdk-17*")]
    if not homes:
        raise SystemExit("JDK 17 not found: set JDK17_HOME")
    return homes[0]


def start_recorder(work, test, started):
    """Start record.py, and return the Java command that goes through it, and the file with the calls."""
    calls, port, certificates = work / "calls.jsonl", free_port(), HERE / ".mitm"
    calls.touch()
    started.append(subprocess.Popen(
        [HERE / ".venv/Scripts/mitmdump", "-q", "-s", HERE / "record.py", "--listen-host", "127.0.0.1", "-p", str(port),
         "--set", f"confdir={certificates}", "--set", "connection_strategy=lazy"],
        env={**os.environ, "CALLS": str(calls), "STANDIN": "1" if test else "0"}, stdout=(work / "recorder.log").open("wb"),
        stderr=subprocess.STDOUT))
    wait_until(lambda: socket.create_connection(("127.0.0.1", port), 1).close() or (certificates / "mitmproxy-ca-cert.pem").exists())
    trust = work / "trust.p12"
    subprocess.run([jdk17() / "bin/keytool", "-importcert", "-noprompt", "-alias", "recorder", "-storepass", "changeit",
                    "-file", certificates / "mitmproxy-ca-cert.pem", "-keystore", trust], check=True, capture_output=True)
    return [str(jdk17() / "bin/java"), "-Dhttps.proxyHost=127.0.0.1", f"-Dhttps.proxyPort={port}",
            f"-Djavax.net.ssl.trustStore={trust}", "-Djavax.net.ssl.trustStorePassword=changeit"], calls


def wait_until(ready, seconds=60):
    end = time.time() + seconds
    while time.time() < end:
        try:
            if ready():
                return
        except (OSError, requests.RequestException):
            pass
        time.sleep(0.25)
    raise SystemExit("A program did not start")


def copy_of(source, copy):
    """A copy of the files that are in Git, without the keys."""
    names = subprocess.run(["git", "ls-files"], cwd=source, check=True, capture_output=True, text=True).stdout.split("\n")
    for name in names:
        if name and not name.endswith(".key"):
            (copy / name).parent.mkdir(parents=True, exist_ok=True)
            shutil.copy(source / name, copy / name)
    return copy


def switch(file, off, on):
    """Put // before the lines with one of the texts in off, and remove it from the lines with one of the texts in on."""
    lines = file.read_bytes().decode("utf-8").split("\n")
    for text, add in [*((t, True) for t in off), *((t, False) for t in on)]:
        found = [i for i, line in enumerate(lines) if text in line and line.strip().startswith("//") != add]
        if len(found) != 1:
            raise SystemExit(f"{file}: expected one line with: {text}")
        i = found[0]
        lines[i] = re.sub(r"^(\s*)", r"\1// ", lines[i], count=1) if add else re.sub(r"^(\s*)// ", r"\1", lines[i], count=1)
    file.write_bytes("\n".join(lines).encode("utf-8"))


def build(project):
    """Build with Maven, as in the READMEs, and return the classpath."""
    file = project / "target/classpath.txt"
    subprocess.run(["mvn", "-q", "compile", "dependency:copy-dependencies", "dependency:build-classpath",
                    f"-Dmdep.outputFile={file}"], cwd=project, check=True, env={**os.environ, "JAVA_HOME": str(jdk17())},
                   shell=os.name == "nt", capture_output=True)
    return f"{project / 'target/classes'}{os.pathsep}{file.read_text(encoding='utf-8').strip()}"


class Game:
    """Plays one run: starts the agents, waits until they end, and collects what they printed and asked."""

    def __init__(self, work, model, java, calls, env, started):
        self.work, self.java, self.calls, self.env, self.started = work, java, calls, env, started
        self.projects = {v: copy_of(self.sources[v], work / v) for v in self.sources}
        for version, project in self.projects.items():
            if model != "gpt-4o-mini":
                self.use(model, version, project / "src/main/astra")
        self.paths = {version: build(project) for version, project in self.projects.items()}
        self.records, self.end = work / "records.txt", work / "stop"
        for version in list(self.sources)[1:]:
            self.add(version, "GlRecords.java")

    def add(self, version, file):
        """Compile one of our Java files next to the agents."""
        folder = self.projects[version] / "target/added"
        subprocess.run([jdk17() / "bin/javac", "-cp", self.paths[version], "-d", folder, HERE / file], check=True)
        self.paths[version] = f"{folder}{os.pathsep}{self.paths[version]}"

    def start(self, version, *options):
        """The Java command of a version. With GL, GlRecords starts the agents and saves GL's records at the end."""
        self.records.unlink(missing_ok=True)
        self.end.unlink(missing_ok=True)
        return [*self.java, *options, "-cp", self.paths[version], *([] if version == "astra-langchain4j" else ["GlRecords"])]

    def run(self, version, command, finished, ask_to_stop=None, quiet=20):
        """Ends when the agents exit, when finished(), or when nothing happens for quiet seconds.
        While the LLM is asked it waits up to 180 seconds, and after an error up to 75: GL tries again after at most 60."""
        log, before = self.work / "output.log", len(self.calls.read_text(encoding="utf-8").splitlines())
        log.write_bytes(b"")
        process = psutil.Popen(command, cwd=self.projects[version] / "target", env=self.env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
        output, times = [], []  # each line, and when it was printed

        def save_output():
            with log.open("ab", buffering=0) as file:
                for line in process.stdout:
                    times.append(round(time.time(), 6))
                    output.append(line.decode("utf-8", "replace").rstrip("\r\n"))
                    file.write(line)

        printing = threading.Thread(target=save_output, daemon=True)
        printing.start()
        self.started.append(process)
        read = lambda: [json.loads(line) for line in self.calls.read_text(encoding="utf-8").splitlines(True)[before:] if line.endswith("\n")]
        start = changed = time.time()
        old, memory, seconds, asked, hung = None, 0, None, 0, False
        while process.poll() is None:
            time.sleep(0.05)
            if seconds is not None:  # asked to stop: it has 10 seconds to save its last lines
                if time.time() - asked > 10:
                    break
                continue
            try:
                memory = max(memory, getattr(process.memory_info(), "peak_wset", 0) or process.memory_info().rss)
            except psutil.Error:
                break
            out = log.read_text(encoding="utf-8", errors="replace")
            events = read()
            if (out, len(events)) != old:
                old, changed = (out, len(events)), time.time()
            limit = 180 if events and events[-1]["event"] == "question" else 75 if events and events[-1]["status"] != 200 else quiet
            if finished(out) or time.time() - changed > limit:
                events = read()  # again: the last answer may have come after the first reading
                seconds, asked = changed - start, time.time()  # the time until its last sign of life
                hung = not finished(out) and bool(events) and events[-1]["event"] == "question"  # the LLM never answered
                if not ask_to_stop:
                    break
                ask_to_stop.touch()
        stop(process)
        self.started.remove(process)
        printing.join(5)
        if seconds is None:  # it ended by itself
            time.sleep(0.2)
            seconds = changed - start
            events = read()
        # When we end it, the last question may be cut off: only what came before counts
        return {"seconds": round(seconds, 2), "memory_mb": round(memory / 2**20),
                "calls": [{k: e[k] for k in ("status", "seconds", "asked", "answered", "to", "request", "response")} for e in events if e["event"] == "answer"],
                "output": output, "output_times": times,
                "records": self.records.read_text(encoding="utf-8").splitlines() if self.records.exists() else [], "hung": hung}


class Ttt(Game):
    """Whole games on the original game server: BasicPlayer (X) against the LLM player (O)."""

    sources = {"astra-langchain4j": CASES / "tic-tac-toe/astra-langchain4j/2llms", "gl": CASES / "tic-tac-toe/gl",
               "gl-proper": CASES / "tic-tac-toe/gl-proper"}

    def __init__(self, *args):
        super().__init__(*args)
        server, port = copy_of(CASES / "tic-tac-toe/astra-langchain4j/server", self.work / "server"), free_port()
        self.boards = f"http://127.0.0.1:{port}/boards"
        self.started.append(subprocess.Popen([jdk17() / "bin/java", "-cp", build(server), "tictactoe.Application", f"--server.port={port}"],
                                             stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL))
        wait_until(lambda: requests.get(self.boards, timeout=1).ok)

    @staticmethod
    def use(model, version, folder):
        player = folder / "DefensiveOpenAIPlayer.astra"
        if version != "astra-langchain4j":
            switch(player, ['"gpt-4o-mini"'], [f'"{model}"'])
        elif model.startswith("gemini"):
            switch(folder / "Main.astra", ['"DefensiveOpenAIPlayer"'], ['"DefensiveGeminiPlayer"'])
            switch(folder / "DefensiveGeminiPlayer.astra", ["GeminiAgent::!initialize"], [f'"{model}"'])
        else:
            switch(player, ["OpenAIAgent::!initialize"], [f'"{model}"'])

    def board(self):
        return requests.get(f"{self.boards}/game1", timeout=5).json()["board"]

    def __call__(self, version):
        requests.post(self.boards, headers={"Slug": "game1"}, timeout=5)  # an empty board
        # A full board ends the game: without this, the original asks the LLM for a move on a full board
        full = lambda: all(cell for row in self.board() for cell in row)
        command = self.start(version, f"-Dgl.records={self.records}", f"-Dgl.stop={self.end}")
        record = self.run(version, [*command, "Main", self.boards], lambda out: "FAILED:" in out or full(),
                          None if version == "astra-langchain4j" else self.end)
        return {**record, "board": self.board()}


class Tower(Game):
    """The original task: build the tower a, b, c. TowerHarness presses New Block three times and reads where the blocks are at the end."""

    sources = {version: CASES / "towerworld" / version for version in ("astra-langchain4j", "gl", "gl-with-check")}

    def __init__(self, *args):
        super().__init__(*args)
        for version in self.sources:
            self.add(version, "TowerHarness.java")

    @staticmethod
    def use(model, version, folder):
        file = folder / "Main.astra"
        if version != "astra-langchain4j":
            switch(file, ['"gpt-4o-mini"'], [f'"{model}"'])
        else:
            switch(file, ["OpenAIAgent::!initialize"], [f'"{model}"'])
            if model.startswith("gemini"):
                switch(file, ["import astra.langchain4j.OpenAIAgent", "agent Main extends OpenAIAgent"],
                       ["import astra.langchain4j.GeminiAgent", "agent Main extends GeminiAgent"])

    def __call__(self, version):
        command = self.start(version, f"-Dgl.records={self.records}", "-Dtower.blocks=3", "-Dtower.timeoutMs=900000", f"-Dtower.stop={self.end}")
        record = self.run(version, [*command, "TowerHarness"], lambda out: False, self.end)
        state = [line.split(" ", 1)[1] for line in record["output"] if line.startswith("[EVAL_FINAL_STATE] ")]
        return {**record, "blocks": json.loads(state[-1]) if state else None}


if __name__ == "__main__":
    main()
