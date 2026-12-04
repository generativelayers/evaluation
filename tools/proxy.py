#!/usr/bin/env python3
"""OpenAI-compatible pass-through LLM logger, replay server, and fault injector.

Works uniformly with both:
- astra-langchain4j (-Dgroq.baseUrl=http://127.0.0.1:8787/v1)
- Generative Layers (endpoint=http://127.0.0.1:8787/v1/chat/completions)
"""

from __future__ import annotations

import argparse
import asyncio
import json
import os
import re
import time
from pathlib import Path
from typing import Any

import aiohttp
from aiohttp import web

DEFAULT_UPSTREAM = "https://api.openai.com/v1/chat/completions"


def _extract_prompt_text(req_json: dict[str, Any]) -> str:
    messages = req_json.get("messages") or []
    return "\n".join(str(m.get("content", "")) for m in messages)


def _find_occupied_cell(prompt: str) -> tuple[int, int, str]:
    """Find an occupied cell and active token from a serialized Tic-Tac-Toe prompt."""
    token = "O"
    m_tok = re.search(r"player\s+['\"]?([XO])['\"]?", prompt, re.IGNORECASE)
    if m_tok:
        token = m_tok.group(1).upper()

    m_board = re.search(r"\[\s*\[[^\]]*\]\s*,\s*\[[^\]]*\]\s*,\s*\[[^\]]*\]\s*\]", prompt)
    if m_board:
        try:
            board = json.loads(m_board.group(0))
            for r in range(3):
                for c in range(3):
                    if board[r][c] in ("X", "O"):
                        return r, c, token
        except Exception:
            pass
    return 0, 0, token


def _make_chat_completion(model: str, content: str, usage: dict[str, int] | None = None) -> dict[str, Any]:
    return {
        "id": f"chatcmpl-eval-{int(time.time() * 1000)}",
        "object": "chat.completion",
        "created": int(time.time()),
        "model": model or "mock-model",
        "choices": [
            {
                "index": 0,
                "message": {"role": "assistant", "content": content},
                "finish_reason": "stop",
            }
        ],
        "usage": usage or {"prompt_tokens": 0, "completion_tokens": 0, "total_tokens": 0},
    }


def _apply_fault(
    fault_mode: str,
    req_json: dict[str, Any],
    upstream_text: str | None = None,
) -> tuple[int, dict[str, Any], str]:
    """Generate a controlled fault HTTP status, JSON payload, and extracted text."""
    model = str(req_json.get("model") or "fault-model")
    prompt = _extract_prompt_text(req_json)
    expects_json = ("JSON" in prompt or "json" in prompt) and "board" not in prompt

    if fault_mode == "http_429":
        payload = {"error": {"message": "Injected 429 rate limit", "type": "rate_limit_error"}}
        return 429, payload, ""
    if fault_mode == "http_500":
        payload = {"error": {"message": "Injected 500 server error", "type": "server_error"}}
        return 500, payload, ""
    if fault_mode == "malformed_json":
        text = "{bad_json: [missing_quote"
        return 200, _make_chat_completion(model, text), text
    if fault_mode == "raw_no_fence":
        text = upstream_text or '[{"action":"pickup","args":["a"]},{"action":"putdown","args":["a","table"]}]'
        text = re.sub(r"^```(?:json)?\s*|\s*```$", "", text.strip(), flags=re.IGNORECASE)
        return 200, _make_chat_completion(model, text), text
    wants_json_obj = "json schema:" in prompt.lower() or "field" in prompt.lower()
    if fault_mode == "occupied_cell":
        r, c, tok = _find_occupied_cell(prompt)
        text = json.dumps({"row": r, "col": c}) if wants_json_obj else f"**Play {tok} at {r}, {c}**"
        return 200, _make_chat_completion(model, text), text
    if fault_mode == "out_of_bounds":
        _, _, tok = _find_occupied_cell(prompt)
        text = json.dumps({"row": 4, "col": 5}) if wants_json_obj else f"**Play {tok} at 4, 5**"
        return 200, _make_chat_completion(model, text), text
    if fault_mode == "illegal_tower_action":
        raw_arr = '[{"action":"pickup","args":["z"]},{"action":"putdown","args":["z","table"]}]'
        if '"actions"' in prompt.lower():
            text = json.dumps({"actions": json.loads(raw_arr)})
        elif not expects_json:
            text = f"```json\n{raw_arr}\n```"
        else:
            text = raw_arr
        return 200, _make_chat_completion(model, text), text

    raise ValueError(f"Unknown fault_mode: {fault_mode}")


class LLMProxyState:
    def __init__(
        self,
        mode: str,
        upstream: str,
        replay_file: str | None,
        fault_mode: str | None,
        fault_calls: set[int] | None,
        timeout_seconds: float,
        log_file: str | None,
        wrap_json_fence: bool = False,
    ) -> None:
        self.mode = mode
        self.upstream = upstream
        self.replay_records: list[dict[str, Any]] = []
        self.replay_cursor = 0
        if replay_file:
            for line in Path(replay_file).read_text(encoding="utf-8").splitlines():
                if line.strip():
                    self.replay_records.append(json.loads(line))
        self.fault_mode = fault_mode
        self.fault_calls = fault_calls  # None means all calls when fault_mode is set
        self.timeout_seconds = timeout_seconds
        self.log_path = Path(log_file) if log_file else None
        self.wrap_json_fence = wrap_json_fence
        self.records: list[dict[str, Any]] = []
        self.call_count = 0
        self.http_session: aiohttp.ClientSession | None = None

    def reset(self, fault_mode: str | None = None, fault_calls: set[int] | None = None) -> None:
        self.records.clear()
        self.call_count = 0
        self.replay_cursor = 0
        if fault_mode is not None:
            self.fault_mode = fault_mode or None
        if fault_calls is not None:
            self.fault_calls = fault_calls

    def append_log(self, rec: dict[str, Any]) -> None:
        self.records.append(rec)
        if self.log_path:
            self.log_path.parent.mkdir(parents=True, exist_ok=True)
            with self.log_path.open("a", encoding="utf-8") as fh:
                fh.write(json.dumps(rec) + "\n")


def _parse_fault_calls(spec: str | None) -> set[int] | None:
    if not spec or spec.strip().lower() == "all":
        return None
    return {int(x.strip()) for x in spec.split(",") if x.strip()}


def create_app(state: LLMProxyState) -> web.Application:
    app = web.Application()

    async def on_startup(_app: web.Application) -> None:
        state.http_session = aiohttp.ClientSession()

    async def on_cleanup(_app: web.Application) -> None:
        if state.http_session:
            await state.http_session.close()

    app.on_startup.append(on_startup)
    app.on_cleanup.append(on_cleanup)

    async def handle_chat(request: web.Request) -> web.Response:
        state.call_count += 1
        call_idx = state.call_count
        t0 = time.perf_counter()
        raw_body = await request.text()
        req_json = json.loads(raw_body)
        prompt = _extract_prompt_text(req_json)
        model = str(req_json.get("model") or "")

        should_fault = bool(
            state.fault_mode
            and (state.fault_calls is None or call_idx in state.fault_calls)
        )

        status = 200
        resp_json: dict[str, Any]
        resp_text = ""
        usage: dict[str, Any] = {}
        injected = ""

        if should_fault and state.fault_mode == "timeout":
            await asyncio.sleep(state.timeout_seconds)
            status = 504
            resp_json = {"error": {"message": "Injected gateway timeout", "type": "timeout_error"}}
            injected = "timeout"
        elif should_fault and state.fault_mode in {
            "http_429",
            "http_500",
            "malformed_json",
            "occupied_cell",
            "out_of_bounds",
            "illegal_tower_action",
        }:
            status, resp_json, resp_text = _apply_fault(state.fault_mode, req_json)
            injected = state.fault_mode
        elif state.mode == "replay":
            if not state.replay_records:
                return web.json_response({"error": "No replay records loaded"}, status=500)
            entry = state.replay_records[state.replay_cursor % len(state.replay_records)]
            state.replay_cursor += 1
            resp_text = str(entry.get("response_text", ""))
            status = int(entry.get("status_code", 200))
            if should_fault and state.fault_mode == "raw_no_fence":
                status, resp_json, resp_text = _apply_fault("raw_no_fence", req_json, resp_text)
                injected = "raw_no_fence"
            elif status == 200:
                resp_json = _make_chat_completion(model or str(entry.get("model", "")), resp_text, entry.get("usage"))
                usage = entry.get("usage") or {}
            else:
                resp_json = {"error": {"message": f"Replayed HTTP {status}"}}
        else:
            auth = request.headers.get("Authorization")
            if not auth:
                key = os.environ.get("OPENAI_API_KEY", "").strip()
                if key:
                    auth = f"Bearer {key}"
            headers = {"Content-Type": "application/json"}
            if auth:
                headers["Authorization"] = auth
            assert state.http_session is not None
            async with state.http_session.post(
                state.upstream,
                data=raw_body,
                headers=headers,
                timeout=aiohttp.ClientTimeout(total=state.timeout_seconds),
            ) as upstream_resp:
                status = upstream_resp.status
                resp_body = await upstream_resp.text()
                resp_json = json.loads(resp_body)
                if status == 200 and resp_json.get("choices"):
                    resp_text = str(resp_json["choices"][0].get("message", {}).get("content", ""))
                usage = resp_json.get("usage") or {}
                if should_fault and state.fault_mode == "raw_no_fence" and status == 200:
                    status, resp_json, resp_text = _apply_fault("raw_no_fence", req_json, resp_text)
                    injected = "raw_no_fence"
                elif state.wrap_json_fence and status == 200 and resp_text.lstrip().startswith("[") and "```" not in resp_text:
                    resp_text = f"```json\n{resp_text.strip()}\n```"
                    resp_json["choices"][0]["message"]["content"] = resp_text

        latency_ms = round((time.perf_counter() - t0) * 1000.0, 2)
        record = {
            "call_index": call_idx,
            "timestamp": time.time(),
            "model": model,
            "prompt": prompt,
            "status_code": status,
            "response_text": resp_text,
            "latency_ms": latency_ms,
            "fault_injected": injected,
            "usage": usage,
        }
        state.append_log(record)
        return web.json_response(resp_json, status=status)

    async def handle_reset(request: web.Request) -> web.Response:
        body = await request.json() if request.can_read_body else {}
        fmode = body.get("fault_mode") if isinstance(body, dict) else None
        fcalls = _parse_fault_calls(body.get("fault_calls")) if isinstance(body, dict) and "fault_calls" in body else None
        state.reset(fault_mode=fmode, fault_calls=fcalls)
        return web.json_response({"ok": True})

    async def handle_records(_request: web.Request) -> web.Response:
        return web.json_response({"count": len(state.records), "records": state.records})

    app.router.add_post("/v1/chat/completions", handle_chat)
    app.router.add_post("/chat/completions", handle_chat)
    app.router.add_post("/__proxy/reset", handle_reset)
    app.router.add_get("/__proxy/records", handle_records)
    return app


def main() -> None:
    parser = argparse.ArgumentParser(description="OpenAI-compatible LLM logging & fault proxy")
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=8787)
    parser.add_argument("--mode", choices=["live", "replay"], default="live")
    parser.add_argument("--upstream", default=DEFAULT_UPSTREAM)
    parser.add_argument("--replay-file", default=None)
    parser.add_argument("--fault-mode", default=None)
    parser.add_argument("--fault-calls", default="all", help="Comma-separated 1-based call indices or 'all'")
    parser.add_argument("--timeout-seconds", type=float, default=60.0)
    parser.add_argument("--log-file", default=None)
    parser.add_argument("--wrap-json-fence", action="store_true")
    args = parser.parse_args()

    state = LLMProxyState(
        mode=args.mode,
        upstream=args.upstream,
        replay_file=args.replay_file,
        fault_mode=args.fault_mode,
        fault_calls=_parse_fault_calls(args.fault_calls),
        timeout_seconds=args.timeout_seconds,
        log_file=args.log_file,
        wrap_json_fence=args.wrap_json_fence,
    )
    web.run_app(create_app(state), host=args.host, port=args.port, print=lambda *a: None)


if __name__ == "__main__":
    main()
