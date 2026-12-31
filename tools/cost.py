"""GL's own memory for each answer, measured with the saved questions and answers. The LLM is not asked again.

    .venv\\Scripts\\python cost.py          with the results
    .venv\\Scripts\\python cost.py --test   with the lines of the tests
"""

import json
import re
import shutil
import subprocess
import sys
from statistics import mean

from results import question_and_answer
from run import CASES, HERE, build, copy_of, jdk17

FOLDER = HERE / ("test" if "--test" in sys.argv else "results")


def saved(call, model):
    """The arguments that the agent gave to gl.call, taken back from the saved question."""
    asked, gemini = json.loads(call["request"]), model.startswith("gemini")
    system = asked["system_instruction"]["parts"][0]["text"] if gemini else asked["messages"][0]["content"]
    temperature = asked["generationConfig"]["temperature"] if gemini else asked["temperature"]
    prompt = question_and_answer(call)[0].removeprefix("Input: ").removesuffix("\nJSON Response:")
    context = re.match(r"Agent beliefs:\n- (.*?)\n\nInstruction:\n(.*)", prompt, re.S)
    return {"provider": "gemini" if gemini else "openai", "model": model, "config": f"temperature={temperature}",
            "prompt": context[2] if context else prompt, "context": context[1] if context else "",
            "fields": ",".join(re.findall(r'"(\w+)": null', system.split("JSON schema: ")[1])), "request": call["request"], "response": call["response"]}


def main():
    print("| | " + " | ".join(["Answers", "GL keeps (KB)", "Question and answer (KB)"]) + " |\n|---|" + "---:|" * 3)
    for game, project in ("ttt", "tic-tac-toe/gl"), ("tower", "towerworld/gl"):
        files = sorted(FOLDER.glob(f"{game}_*.jsonl"))
        if not files:
            continue
        work = HERE / ".work" / f"cost_{game}"
        shutil.rmtree(work, ignore_errors=True)
        path = build(copy_of(CASES / project, work))
        subprocess.run([jdk17() / "bin/javac", "-cp", path, "-d", work / "target/classes", HERE / "GlCost.java"], check=True)
        for file in files:
            runs = [json.loads(line) for line in file.read_text(encoding="utf-8").splitlines()]
            calls = [c for r in runs if r["version"] != "astra-langchain4j" and not r["service_error"] for c in r["calls"] if c["status"] == 200]
            if not calls:
                continue
            model, answers = runs[0]["model"], work / "answers.json"
            answers.write_text(json.dumps([saved(c, model) for c in calls]), encoding="utf-8")
            out = subprocess.run([jdk17() / "bin/java", "-Xmx3g", "-cp", path, "gl.provider.GlCost", answers], check=True,
                                 env={"SYSTEMROOT": "C:\\Windows", "OPENAI_API_KEY": "none", "GEMINI_API_KEY": "none"}, capture_output=True, text=True).stdout
            kept = float(re.search(r"RESULT (\S+)", out)[1])
            text = mean(len(c["request"].encode()) + len(c["response"].encode()) for c in calls)
            print(f"| {game}, {model} | {len(calls)} | {kept / 1024:.1f} | {text / 1024:.1f} |", flush=True)


if __name__ == "__main__":
    main()
