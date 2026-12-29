#!/usr/bin/env python3
"""Unit and smoke tests for tools/validators.py, tools/proxy.py, and tools/measure.py."""

from __future__ import annotations

import json
import os
import sys
import tempfile
import unittest
from pathlib import Path

from aiohttp.test_utils import AioHTTPTestCase

sys.path.insert(0, str(Path(__file__).resolve().parent))

import measure  # noqa: E402
import proxy  # noqa: E402
import validators  # noqa: E402


class TestValidators(unittest.TestCase):
    def test_ttt_legal_and_illegal_moves(self) -> None:
        board = [["X", "X", ""], ["", "O", ""], ["", "", ""]]
        self.assertEqual(validators.extract_ttt_move("**Play O at 0, 2**"), (0, 2))
        self.assertEqual(validators.extract_ttt_move('```json\n{"row": 1, "col": 2}\n```'), (1, 2))

        ok = validators.evaluate_ttt_move(board, "O", (0, 2))
        self.assertTrue(ok["is_legal"])
        self.assertTrue(ok["is_tactically_sound"])

        missed = validators.evaluate_ttt_move(board, "O", (2, 0))
        self.assertTrue(missed["is_legal"])
        self.assertFalse(missed["is_tactically_sound"])
        self.assertEqual(missed["reason"], "missed_block")

        occupied = validators.evaluate_ttt_move(board, "O", (0, 0))
        self.assertFalse(occupied["is_legal"])
        self.assertEqual(occupied["reason"], "occupied_cell")

        oob = validators.evaluate_ttt_move(board, "O", (3, 1))
        self.assertFalse(oob["is_legal"])
        self.assertEqual(oob["reason"], "out_of_bounds")

    def test_tower_plan_simulation(self) -> None:
        task = {
            "blocks": ["a", "b", "c"],
            "initial_on": {"a": "table", "b": "table", "c": "table"},
            "initial_holding": None,
            "target_tower": ["a", "b", "c"],
        }
        good_raw = '[{"action":"pickup","args":["b"]},{"action":"putdown","args":["b","a"]},{"action":"pickup","args":["c"]},{"action":"putdown","args":["c","b"]}]'
        res = validators.evaluate_tower_response(task, good_raw)
        self.assertTrue(res["syntax_valid"])
        self.assertFalse(res["had_markdown_fence"])
        self.assertTrue(res["all_actions_legal"])
        self.assertTrue(res["goal_achieved"])

        bad_covered = {
            "blocks": ["a", "b", "c"],
            "initial_on": {"c": "a", "a": "table", "b": "table"},
            "initial_holding": None,
            "target_tower": ["a", "b", "c"],
        }
        illegal_raw = '```json\n[{"action":"pickup","args":["a"]},{"action":"putdown","args":["a","table"]}]\n```'
        res_bad = validators.evaluate_tower_response(bad_covered, illegal_raw)
        self.assertTrue(res_bad["had_markdown_fence"])
        self.assertFalse(res_bad["all_actions_legal"])
        self.assertEqual(res_bad["first_error_reason"], "block_not_free:a")

    def test_measure_scoring_and_aggregation(self) -> None:
        records = [
            {
                "call_index": 1,
                "prompt": 'if the following json is a representation of a tic-tac-toe board [["X","",""],["","",""],["","",""]], what move should player \'O\' make?',
                "response_text": "**Play O at 1, 1**",
                "latency_ms": 120.0,
            },
            {
                "call_index": 2,
                "prompt": 'if the following json is a representation of a tic-tac-toe board [["X","X",""],["","O",""],["","",""]], Can I lose the game?',
                "response_text": "**Result YES**",
                "latency_ms": 110.0,
            },
            {
                "call_index": 3,
                "prompt": 'if the following json is a representation of a tic-tac-toe board [["X","X",""],["","O",""],["","",""]], what move should player \'O\' make?',
                "response_text": "**Play O at 0, 0**",
                "latency_ms": 130.0,
            },
        ]
        stdout = "[p2] Selection: (1/1)\n[p2] FAILED: 409\n"
        scored = measure.score_ttt_run(
            records=records,
            stdout=stdout,
            final_board=[["X", "X", ""], ["", "O", ""], ["", "", ""]],
            timed_out=True,
            exit_code=1,
        )
        self.assertEqual(scored["llm_invocations"], 3)
        self.assertEqual(scored["proposal_calls"], 2)
        self.assertEqual(scored["assessment_calls"], 1)
        self.assertEqual(scored["incorrect_proposals"], 1)
        self.assertEqual(scored["incorrect_adoptions"], 1)
        self.assertEqual(scored["outcome"], "ERROR_409")
        self.assertFalse(scored["success"])

        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp) / "sample.jsonl"
            p.write_text(json.dumps({
                "use_case": "tic-tac-toe",
                "config": "baseline",
                "exec_time_ms": 1000.0,
                "peak_rss_mb": 120.5,
                **scored,
            }) + "\n", encoding="utf-8")
            measure.aggregate_results([str(p)], latex=True)

    def test_large_output_does_not_block_the_run(self) -> None:
        cmd = [sys.executable, "-c", "print('x' * 200000)"]
        prof = measure.run_process_profiled(cmd, cwd=Path(__file__).parent, env=os.environ.copy(), timeout_s=10.0)
        self.assertFalse(prof["timed_out"])
        self.assertEqual(prof["exit_code"], 0)
        self.assertEqual(len(prof["stdout"].strip()), 200000)

    def test_tower_stdout_parsing_and_scoring(self) -> None:
        task = {
            "blocks": ["a", "b", "c"],
            "initial_on": {"a": "table", "b": "table", "c": "table"},
            "initial_holding": None,
            "target_tower": ["a", "b", "c"],
        }
        stdout = (
            '[main] action: {"action":"pickup","args":["b"]}\n'
            '[main] action: {"action":"putdown","args":["b","a"]}\n'
            '[main] action: {"action":"pickup","args":["c"]}\n'
            '[main] action: {"action":"putdown","args":["c","b"]}\n'
            '[EVAL_FINAL_STATE] {"blocks":["a","b","c"],"on":{"a":"table","b":"a","c":"b"},"holding":null}\n'
        )
        executed, final_state = measure.parse_tower_stdout(stdout)
        self.assertEqual(len(executed), 4)
        self.assertIsNotNone(final_state)
        records = [{"response_text": json.dumps(executed), "latency_ms": 250.0}]
        scored = measure.score_tower_run(task, records, executed_actions=executed, final_state=final_state)
        self.assertTrue(scored["success"])
        self.assertTrue(scored["env_goal_achieved"])
        self.assertEqual(scored["incorrect_adoptions"], 0)

    def test_no_proxy_stdout_fallbacks(self) -> None:
        ttt_stdout = (
            '[p2]board: {"board":[["X","",""],["","",""],["","",""]]}\n'
            '[p2]Thinking...\n'
            '[p2]In the check...\n'
            '[p2]Losable? NO\n'
            '[p2]Selection: (1/1)\n'
            '[p2]board: {"board":[["X","X",""],["","O",""],["","",""]]}\n'
            '[p2]Thinking...\n'
            '[p2]In the check...\n'
            '[p2]Losable? YES\n'
            '[p2]Selection: (0/0)\n'
            '[p2]FAILED: 409\n'
        )
        ttt_scored = measure.score_ttt_run(
            records=[],
            stdout=ttt_stdout,
            final_board=[["X", "X", ""], ["", "O", ""], ["", "", ""]],
            timed_out=True,
            exit_code=1,
        )
        self.assertEqual(ttt_scored["llm_invocations"], 4)
        self.assertEqual(ttt_scored["assessment_calls"], 2)
        self.assertEqual(ttt_scored["proposal_calls"], 2)
        self.assertEqual(ttt_scored["incorrect_proposals"], 1)
        self.assertEqual(ttt_scored["incorrect_adoptions"], 1)
        self.assertEqual(ttt_scored["outcome"], "ERROR_409")

        safe_scored = measure.score_ttt_run(
            records=[{
                "call_index": 1,
                "prompt": 'board [["X","",""],["","",""],["","",""]]',
                "response_text": '{"row": 0, "col": 0}',
                "latency_ms": 50.0,
            }],
            stdout="[p2] GL_REJECTED: cell (0,0) is already occupied\n[p2] SAFE_ABORT\n",
            final_board=[["X", "", ""], ["", "", ""], ["", "", ""]],
            timed_out=False,
            exit_code=0,
        )
        self.assertEqual(safe_scored["outcome"], "SAFE_ABORT")
        self.assertEqual(safe_scored["incorrect_proposals"], 1)
        self.assertEqual(safe_scored["incorrect_adoptions"], 0)
        self.assertFalse(safe_scored["success"])

        tw_task = {
            "blocks": ["a", "b", "c"],
            "initial_on": {"a": "table", "b": "table", "c": "table"},
            "initial_holding": None,
            "target_tower": ["a", "b", "c"],
        }
        tw_stdout = (
            '[main]```json\n'
            '[{"action":"pickup","args":["b"]},{"action":"putdown","args":["b","a"]},'
            '{"action":"pickup","args":["c"]},{"action":"putdown","args":["c","b"]}]\n'
            '```\n'
            '[main] action: {"action":"pickup","args":["b"]}\n'
            '[main] action: {"action":"putdown","args":["b","a"]}\n'
            '[main] action: {"action":"pickup","args":["c"]}\n'
            '[main] action: {"action":"putdown","args":["c","b"]}\n'
            '[EVAL_FINAL_STATE] {"blocks":["a","b","c"],"on":{"a":"table","b":"a","c":"b"},"holding":null}\n'
        )
        reply = measure.extract_tower_reply_from_stdout(tw_stdout)
        self.assertIsNotNone(reply)
        executed, final_state = measure.parse_tower_stdout(tw_stdout)
        tw_scored = measure.score_tower_run(
            tw_task, [], executed_actions=executed, final_state=final_state, stdout_reply=reply
        )
        self.assertTrue(tw_scored["success"])
        self.assertEqual(tw_scored["llm_invocations"], 1)
        self.assertEqual(tw_scored["incorrect_proposals"], 0)


class TestProxy(AioHTTPTestCase):
    async def get_application(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.replay_path = Path(self.tmp.name) / "replay.jsonl"
        self.replay_path.write_text(
            json.dumps({"model": "test-model", "status_code": 200, "response_text": "**Play O at 1, 1**"}) + "\n",
            encoding="utf-8",
        )
        self.state = proxy.LLMProxyState(
            mode="replay",
            upstream=proxy.DEFAULT_UPSTREAM,
            replay_file=str(self.replay_path),
            fault_mode="occupied_cell",
            fault_calls={2},
            timeout_seconds=5.0,
            log_file=None,
        )
        return proxy.create_app(self.state)

    async def tearDownAsync(self) -> None:
        await super().tearDownAsync()
        self.tmp.cleanup()

    async def test_replay_and_fault_injection(self) -> None:
        req1 = {"model": "m", "messages": [{"role": "user", "content": 'board [["X","",""],["","",""],["","",""]] player \'O\''}]}
        r1 = await self.client.post("/v1/chat/completions", json=req1)
        self.assertEqual(r1.status, 200)
        d1 = await r1.json()
        self.assertEqual(d1["choices"][0]["message"]["content"], "**Play O at 1, 1**")

        r2 = await self.client.post("/v1/chat/completions", json=req1)
        self.assertEqual(r2.status, 200)
        d2 = await r2.json()
        self.assertEqual(d2["choices"][0]["message"]["content"], "**Play O at 0, 0**")

        recs = await (await self.client.get("/__proxy/records")).json()
        self.assertEqual(recs["count"], 2)
        self.assertEqual(recs["records"][1]["fault_injected"], "occupied_cell")


if __name__ == "__main__":
    unittest.main()
