#!/usr/bin/env python3
"""Tests of the rules in validators.py."""

import unittest

import validators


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


if __name__ == "__main__":
    unittest.main()
