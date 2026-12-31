"""The recorder: a mitmproxy script, started by run.py. The agents reach the LLM through it, unchanged.

It writes every question and answer to the file in CALLS. It never writes the keys (no headers, no URL parameters).
With STANDIN=1 it answers by itself and nothing leaves this computer. This is only for testing the scripts.
CASE=stuck gives only impossible plans and taken cells, and CASE=down plays a service that does not work.
"""

import json
import os
import re

from mitmproxy import http

CALLS, STANDIN = os.environ["CALLS"], os.environ.get("STANDIN") == "1"
CASE = os.environ.get("CASE")


def write(**event):
    with open(CALLS, "a", encoding="utf-8") as file:
        file.write(json.dumps(event) + "\n")


def request(flow: http.HTTPFlow):
    write(event="question", id=flow.id)
    if STANDIN:
        flow.response = http.Response.make(503 if CASE == "down" else 200, stand_in(json.loads(flow.request.text)), {"Content-Type": "application/json"})


def response(flow: http.HTTPFlow):
    write(event="answer", id=flow.id, status=flow.response.status_code,
          seconds=round(flow.response.timestamp_end - flow.request.timestamp_start, 3),
          asked=flow.request.timestamp_start, answered=flow.response.timestamp_end,
          to=flow.request.host + flow.request.path.split("?")[0],
          request=flow.request.text, response=flow.response.text)


def error(flow: http.HTTPFlow):
    write(event="answer", id=flow.id, status=0, seconds=0, asked=0, answered=0, to=flow.request.host, request=flow.request.text, response=str(flow.error))


def stand_in(body):
    """Test answers: a taken cell first, then an empty one; a bad plan first, then a good one."""
    q = json.dumps(body)
    gl = "JSON schema" in q
    text = body["messages"][-1]["content"] if "messages" in body else body["contents"][-1]["parts"][-1]["text"]
    stand_in.n = getattr(stand_in, "n", 0) + 1
    step = lambda action, *args: {"action": action, "args": list(args)}
    if "Can I lose" in text:
        a = '{"answer": "YES"}' if "Return answer" in text else '{"answer": "Result YES"}' if gl else "**Result YES**"
    elif "tic-tac-toe" in text:
        board = json.loads(re.search(r'"board"\s*:\s*(\[\[.*?\]\])', text).group(1))
        x, y = [(i, j) for i in range(3) for j in range(3) if board[i][j] == "" or stand_in.n % 5 == 0 or CASE == "stuck"][0]
        a = json.dumps({"x": x, "y": y} if "Return x and y" in text else {"answer": f"Play O at {x}, {y}"}) if gl else f"**Play O at {x}, {y}**"
    elif "Does this plan build the tower?" in text:
        a = '{"review": "b must be on a, and c on b"}'
    else:
        good = [step("pickup", "b"), step("putdown", "b", "a"), step("pickup", "c"), step("putdown", "c", "b")]
        bad = [step("pickup", "a"), step("putdown", "a", "b"), step("pickup", "c"), step("putdown", "c", "a")]
        plan = good if "Review:" in text or stand_in.n % 2 else bad
        if CASE == "stuck":
            plan = [step("pickup", "b"), step("pickup", "c")]
        a = json.dumps({"actions": plan}) if gl else f"```json\n{json.dumps(plan)}\n```"
    if "messages" in body:
        return json.dumps({"id": "x", "object": "chat.completion", "created": 1, "model": "stand-in", "choices": [
            {"index": 0, "finish_reason": "stop", "message": {"role": "assistant", "content": a}}],
            "usage": {"prompt_tokens": 1, "completion_tokens": 1, "total_tokens": 2}})
    return json.dumps({"candidates": [{"content": {"role": "model", "parts": [{"text": a}]}, "finishReason": "STOP"}],
                       "usageMetadata": {"promptTokenCount": 1, "candidatesTokenCount": 1, "totalTokenCount": 2}})
