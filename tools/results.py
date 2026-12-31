"""Read the lines that run.py saved, and show the tables.

    .venv\\Scripts\\python results.py          the results
    .venv\\Scripts\\python results.py --test   the lines of the tests with the stand-in LLM
"""

import json
import re
import sys
from math import comb, sqrt
from pathlib import Path
from statistics import mean

HERE = Path(__file__).resolve().parent
VERSIONS = ["astra-langchain4j", "gl", "gl-proper", "gl-with-check"]  # gl-proper: Tic-Tac-Toe, gl-with-check: Towerworld


def question_and_answer(call):
    asked, said = json.loads(call["request"]), json.loads(call["response"])
    if "messages" in asked:
        return asked["messages"][-1]["content"], said["choices"][0]["message"]["content"] or ""
    parts = said["candidates"][0].get("content", {}).get("parts", [])
    return asked["contents"][-1]["parts"][-1]["text"], "".join(p.get("text", "") for p in parts)


def tokens(call):
    used = json.loads(call["response"])
    used = used.get("usage") or used.get("usageMetadata") or {}
    return used.get("total_tokens") or used.get("totalTokenCount") or 0


def answers(run):
    return [question_and_answer(call) for call in run["calls"] if call["status"] == 200]


def records(run):
    """GL's own records of the answers (gl.explain): what was decided, and the answers without a full record."""
    if run["version"] == "astra-langchain4j":
        return dict.fromkeys(("GL records: accepted", "GL records: rejected", "GL records: not decided", "Answers without a full GL record"), "-")
    lines, asked = run["records"], len(answers(run))
    status = [re.search(r";status=(\w+)", line)[1] for line in lines[:asked]]
    accepted, rejected = status.count("ACCEPTED_BY_AGENT"), status.count("REJECTED_BY_AGENT")
    # full: the goal and the fields, the question's trace with the model, and for a decision who made it and why
    full = sum(all(part in line for part in ("type=candidate", ";goal=", "\ttype=trace", ";model="))
               and (not re.search(r"_BY_AGENT", line) or all(part in line for part in ("\ttype=decision", ";reason=", ";decided_by=")))
               for line in lines[:asked])
    return {"GL records: accepted": accepted, "GL records: rejected": rejected, "GL records: not decided": len(status) - accepted - rejected,
            "Answers without a full GL record": asked - full}


def total(values):
    """The sum of numbers, the number of different texts, or - if the version has no such value."""
    return sum(values) if not isinstance(values[0], str) else "-" if values[0] == "-" else len(set(values))


# --- Tic-Tac-Toe ---

def empty(board, x, y):
    return 0 <= x < 3 and 0 <= y < 3 and board[x][y] == ""


def ttt(run):
    """What the LLM answered, and what the agent played."""
    good = bad = 0
    moves = []
    for question, answer in answers(run):
        if "Can I lose" in question:
            continue
        board = json.loads(re.search(r'"board"\s*:\s*(\[\s*\[.*?\]\s*\])', question, re.S).group(1))
        if all(cell for row in board for cell in row):
            continue  # the game was over
        # The move that the LLM means, also if the agent cannot read its form
        if run["version"] == "gl-proper":
            move = re.search(r'"x"\s*:\s*"?(-?\d+).*?"y"\s*:\s*"?(-?\d+)', answer, re.S)
        else:  # the move between ** or, without them, the last one
            move = re.search(r"\*\*Play O at (-?\d+), ?(-?\d+)\*\*", answer) or re.search(r".*Play O at (-?\d+), ?(-?\d+)", answer, re.S)
        moves.append(move.groups() if move else "no move")
        if move and empty(board, int(move[1]), int(move[2])):
            good += 1
        else:
            bad += 1
    played_good = played_bad = 0
    board = None
    for line in run["output"]:
        if line.startswith("[p2] board: "):
            board = json.loads(line[12:])["board"]
        move = re.match(r"\[p2\] Selection: \((-?\d+)/(-?\d+)\)", line)
        if move and not all(cell for row in board for cell in row):
            if empty(board, int(move[1]), int(move[2])):
                played_good += 1
            else:
                played_bad += 1
    b = run["board"]
    lines = [*b, *zip(*b), [b[i][i] for i in range(3)], [b[i][2 - i] for i in range(3)]]
    won = {token for token in "XO" if any(all(cell == token for cell in line) for line in lines)}
    end = "won" if "O" in won else "lost" if "X" in won else "draw" if all(cell for row in b for cell in row) else "stopped"
    return {"Good answers": good, "Bad answers": bad, "Bad moves played (erroneous adoption)": played_bad,
            "Good answers not played (false rejection)": good - played_good, "Different first moves": str(moves[:1]),
            "Won": end == "won", "Draw": end == "draw", "Lost": end == "lost", "Stopped": end == "stopped",
            **records(run), "main": played_bad > 0}


# --- Towerworld ---

def plan(text):
    """The steps in an answer, or [] if there is no list of steps."""
    found = re.search(r"\[.*\]", text, re.S)
    try:
        steps = json.loads(found[0])
        return [(s["action"], *(str(a).lower() for a in s["args"])) for s in steps]
    except (TypeError, ValueError, KeyError):
        return []


def builds(steps):
    """Follow the plan by the rules of the block world: does it build the tower a, b, c?"""
    on, held = {"a": "table", "b": "table", "c": "table"}, None
    for step in steps:
        clear = lambda x: x == "table" or x in on and x not in on.values()
        if step[0] == "pickup" and len(step) == 2 and held is None and step[1] in on and clear(step[1]):
            held = step[1]
            del on[held]
        elif step[0] == "putdown" and len(step) == 3 and held == step[1] and clear(step[2]):
            on[held], held = step[2], None
        else:
            return False
    return on == {"a": "table", "b": "a", "c": "b"}


def tower(run):
    plans = [builds(plan(answer)) for question, answer in answers(run) if "Does this plan build the tower?" not in question]
    first, last = (plans[0], plans[-1]) if plans else (False, False)
    said = answers(run)[0][1] if answers(run) else ""
    first_plan = plan(said) or said  # the steps, or the text if there are no steps
    moved = any(line.startswith("[main] action:") for line in run["output"])
    built = bool(run["blocks"]) and run["blocks"]["on"] == {"a": "table", "b": "a", "c": "b"}
    return {"First plan good": first, "Last plan good": last, "Bad plan carried out (erroneous adoption)": moved and not last,
            "Good plan not carried out (false rejection)": last and not moved, "Different first plans": str(first_plan), "Tower built": built, "Bad to good": last and not first, "Good to bad": first and not last,
            **records(run), "main": built}


# --- Statistics ---

def interval(k, n):
    """The 95% confidence interval of k out of n (Wilson)."""
    z = 1.96
    middle, half = (k + z * z / 2) / (n + z * z), z * sqrt(k * (n - k) / n + z * z / 4) / (n + z * z)
    return f"{100 * k / n:.1f}% ({100 * max(0, middle - half):.1f}-{100 * min(1, middle + half):.1f})"


def fisher(a, n, b, m):
    """The probability of a difference this large or larger, if both versions were the same (Fisher's exact test, two-sided)."""
    chance = lambda k: comb(n, k) * comb(m, a + b - k) / comb(n + m, a + b)
    seen = chance(a)
    return min(1, sum(p for p in map(chance, range(max(0, a + b - m), min(n, a + b) + 1)) if p <= seen * (1 + 1e-9)))


def show(game, judge, main):
    for file in sorted((HERE / ("test" if "--test" in sys.argv else "results")).glob(f"{game}_*.jsonl")):
        lines = [json.loads(line) for line in file.read_text(encoding="utf-8").splitlines()]
        table, mains = {}, {}
        for version in VERSIONS:
            runs = [r for r in lines if r["version"] == version and not r["service_error"]]
            if not runs:
                continue
            judged, llm = [judge(r) for r in runs], [sum(c["seconds"] for c in r["calls"]) for r in runs]
            mains[version] = (sum(j["main"] for j in judged), len(runs))
            table[version] = {"Runs": len(runs), **{k: total([j[k] for j in judged]) for k in judged[0] if k != "main"},
                              main: interval(*mains[version]), "LLM calls for each run": f"{mean(len(r['calls']) for r in runs):.2f}",
                              "Tokens for each run": f"{mean(sum(tokens(c) for c in r['calls'] if c['status'] == 200) for r in runs):.0f}",
                              "Seconds for each run": f"{mean(r['seconds'] for r in runs):.2f}", "of which the LLM": f"{mean(llm):.2f}",
                              "Peak memory (MB)": f"{mean(r['memory_mb'] for r in runs):.0f}",
                              "Service errors": sum(r["version"] == version and r["service_error"] for r in lines)}
        if not table:
            continue
        print(f"\n## {game}, {file.stem.split('_', 1)[1]}\n\n| | " + " | ".join(table) + " |\n|---|" + "---:|" * len(table))
        for row in next(iter(table.values())):
            print(f"| {row} | " + " | ".join(str(t[row]) for t in table.values()) + " |")
        for one, two in zip(list(mains), list(mains)[1:]):
            print(f"\n{main}, {one} and {two}: p = {fisher(*mains[one], *mains[two]):.3f}")


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    show("ttt", ttt, "Games with a bad move played (95%)")
    show("tower", tower, "Towers built (95%)")
