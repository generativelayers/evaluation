#!/usr/bin/env python3
"""Independent semantic validators for Tic-Tac-Toe and Towerworld.

Separate from BDI agents and GL so correctness and adoption metrics are
evaluated against exact domain rules.
"""

from __future__ import annotations

import copy
import json
import re
from typing import Any


# ---------------------------------------------------------------------------
# Tic-Tac-Toe validator
# ---------------------------------------------------------------------------

def other_player(token: str) -> str:
    return "O" if token.upper() == "X" else "X"


def check_ttt_winner(board: list[list[str]]) -> str | None:
    lines = []
    for i in range(3):
        lines.append([board[i][0], board[i][1], board[i][2]])
        lines.append([board[0][i], board[1][i], board[2][i]])
    lines.append([board[0][0], board[1][1], board[2][2]])
    lines.append([board[0][2], board[1][1], board[2][0]])
    for line in lines:
        if line[0] in ("X", "O") and line[0] == line[1] == line[2]:
            return line[0]
    if all(board[r][c] in ("X", "O") for r in range(3) for c in range(3)):
        return "DRAW"
    return None


def legal_ttt_moves(board: list[list[str]]) -> list[tuple[int, int]]:
    return [(r, c) for r in range(3) for c in range(3) if board[r][c] == ""]


def immediate_wins(board: list[list[str]], token: str) -> list[tuple[int, int]]:
    wins = []
    for r, c in legal_ttt_moves(board):
        b2 = copy.deepcopy(board)
        b2[r][c] = token
        if check_ttt_winner(b2) == token:
            wins.append((r, c))
    return wins


def extract_ttt_board_from_prompt(prompt: str) -> list[list[str]] | None:
    m = re.search(r"\[\s*\[[^\]]*\]\s*,\s*\[[^\]]*\]\s*,\s*\[[^\]]*\]\s*\]", prompt)
    if not m:
        return None
    try:
        board = json.loads(m.group(0))
        if len(board) == 3 and all(isinstance(row, list) and len(row) == 3 for row in board):
            return board
    except Exception:
        pass
    return None


def classify_ttt_prompt(prompt: str) -> str:
    low = prompt.lower()
    if "**result" in low or "can i lose" in low or "is placing" in low or "review" in low or "critique" in low:
        return "assessment"
    return "proposal"


def extract_ttt_move(text: str) -> tuple[int, int] | None:
    if not text:
        return None
    # 1. **Play X at r, c** or Play X at (r, c)
    m = re.search(r"Play\s+[XO'\" ]+\s+at\s*\(?\s*(-?\d+)\s*,\s*(-?\d+)\s*\)?", text, re.IGNORECASE)
    if m:
        return int(m.group(1)), int(m.group(2))
    # 2. JSON object with row/col or x/y
    cleaned = re.sub(r"^```(?:json)?\s*|\s*```$", "", text.strip(), flags=re.IGNORECASE)
    m_obj = re.search(r"\{.*\}", cleaned, re.DOTALL)
    if m_obj:
        try:
            obj = json.loads(m_obj.group(0))
            if "row" in obj and ("col" in obj or "column" in obj):
                return int(obj["row"]), int(obj.get("col", obj.get("column")))
            if "x" in obj and "y" in obj:
                return int(obj["x"]), int(obj["y"])
        except Exception:
            pass
    return None


def evaluate_ttt_move(
    board: list[list[str]],
    player: str,
    move: tuple[int, int] | None,
) -> dict[str, Any]:
    if move is None:
        return {
            "syntax_valid": False,
            "in_bounds": False,
            "cell_empty": False,
            "is_legal": False,
            "is_tactically_sound": False,
            "reason": "parse_error",
        }
    r, c = move
    in_bounds = 0 <= r < 3 and 0 <= c < 3
    if not in_bounds:
        return {
            "syntax_valid": True,
            "in_bounds": False,
            "cell_empty": False,
            "is_legal": False,
            "is_tactically_sound": False,
            "reason": "out_of_bounds",
        }
    cell_empty = board[r][c] == ""
    if not cell_empty:
        return {
            "syntax_valid": True,
            "in_bounds": True,
            "cell_empty": False,
            "is_legal": False,
            "is_tactically_sound": False,
            "reason": "occupied_cell",
        }

    wins = immediate_wins(board, player)
    blocks = immediate_wins(board, other_player(player))
    tactical_ok = True
    tactical_note = "ok"
    if wins and (r, c) not in wins:
        tactical_ok = False
        tactical_note = "missed_win"
    elif not wins and blocks and (r, c) not in blocks:
        tactical_ok = False
        tactical_note = "missed_block"

    return {
        "syntax_valid": True,
        "in_bounds": True,
        "cell_empty": True,
        "is_legal": True,
        "is_tactically_sound": tactical_ok,
        "reason": tactical_note,
    }


# ---------------------------------------------------------------------------
# Towerworld (Blocks World) validator
# ---------------------------------------------------------------------------

def extract_tower_actions(text: str) -> tuple[list[dict[str, Any]] | None, bool, str | None]:
    """Return (actions_list, had_markdown_fence, parse_error)."""
    if not text or not text.strip():
        return None, False, "empty_response"

    had_fence = bool(re.search(r"```(?:json)?\s*[\s\S]*?```", text, re.IGNORECASE))
    m_fence = re.search(r"```(?:json)?\s*([\s\S]*?)```", text, re.IGNORECASE)
    candidate = m_fence.group(1).strip() if m_fence else text.strip()

    # Fall back to finding outermost JSON array if text includes surrounding prose
    if not candidate.startswith("["):
        m_arr = re.search(r"\[[\s\S]*\]", candidate)
        if m_arr:
            candidate = m_arr.group(0)

    try:
        parsed = json.loads(candidate)
    except Exception as exc:
        return None, had_fence, f"json_error: {exc}"

    if isinstance(parsed, dict) and isinstance(parsed.get("actions"), list):
        parsed = parsed["actions"]

    if not isinstance(parsed, list):
        return None, had_fence, "not_a_list"
    return parsed, had_fence, None


def _is_free(entity: str, on_map: dict[str, str]) -> bool:
    if entity == "table":
        return True
    return entity not in on_map.values()


def simulate_tower_plan(
    blocks: list[str],
    initial_on: dict[str, str],
    initial_holding: str | None,
    target_tower: list[str],
    actions: list[dict[str, Any]] | None,
) -> dict[str, Any]:
    """Symbolically execute a Towerworld action list and verify goal satisfaction."""
    norm_blocks = {b.lower() for b in blocks}
    on_map = {k.lower(): v.lower() for k, v in initial_on.items()}
    holding = initial_holding.lower() if initial_holding else None
    target = [b.lower() for b in target_tower]

    if actions is None:
        return {
            "syntax_valid": False,
            "all_actions_legal": False,
            "goal_achieved": False,
            "steps_executed": 0,
            "first_error_step": 0,
            "first_error_reason": "unparseable_plan",
            "final_on": on_map,
            "final_holding": holding,
        }

    for idx, step in enumerate(actions):
        if not isinstance(step, dict):
            return {
                "syntax_valid": False,
                "all_actions_legal": False,
                "goal_achieved": False,
                "steps_executed": idx,
                "first_error_step": idx,
                "first_error_reason": "step_not_object",
                "final_on": on_map,
                "final_holding": holding,
            }
        act = str(step.get("action", "")).lower().strip()
        raw_args = step.get("args")
        if not isinstance(raw_args, list):
            return {
                "syntax_valid": False,
                "all_actions_legal": False,
                "goal_achieved": False,
                "steps_executed": idx,
                "first_error_step": idx,
                "first_error_reason": "args_not_list",
                "final_on": on_map,
                "final_holding": holding,
            }
        args = [str(a).lower().strip() for a in raw_args]

        if act == "pickup":
            if len(args) != 1:
                err = "pickup_arity"
            elif args[0] not in norm_blocks:
                err = f"unknown_block:{args[0]}"
            elif holding is not None:
                err = f"gripper_not_empty:holding_{holding}"
            elif not _is_free(args[0], on_map):
                err = f"block_not_free:{args[0]}"
            else:
                holding = args[0]
                on_map.pop(args[0], None)
                continue
        elif act == "putdown":
            if len(args) != 2:
                err = "putdown_arity"
            elif args[0] not in norm_blocks:
                err = f"unknown_block:{args[0]}"
            elif holding != args[0]:
                err = f"not_holding:{args[0]}"
            elif args[1] != "table" and args[1] not in norm_blocks:
                err = f"unknown_target:{args[1]}"
            elif args[1] == args[0]:
                err = f"self_stack:{args[0]}"
            elif not _is_free(args[1], on_map):
                err = f"target_not_free:{args[1]}"
            else:
                holding = None
                on_map[args[0]] = args[1]
                continue
        else:
            err = f"unknown_action:{act}"

        return {
            "syntax_valid": True,
            "all_actions_legal": False,
            "goal_achieved": False,
            "steps_executed": idx,
            "first_error_step": idx,
            "first_error_reason": err,
            "final_on": on_map,
            "final_holding": holding,
        }

    # Verify goal tower(target): target[0] on table, target[i] on target[i-1], nothing held
    goal_ok = holding is None and len(target) > 0 and on_map.get(target[0]) == "table"
    if goal_ok:
        for i in range(1, len(target)):
            if on_map.get(target[i]) != target[i - 1]:
                goal_ok = False
                break

    return {
        "syntax_valid": True,
        "all_actions_legal": True,
        "goal_achieved": goal_ok,
        "steps_executed": len(actions),
        "first_error_step": None,
        "first_error_reason": None if goal_ok else "goal_not_satisfied",
        "final_on": on_map,
        "final_holding": holding,
    }


def evaluate_tower_response(task: dict[str, Any], text: str) -> dict[str, Any]:
    actions, had_fence, parse_err = extract_tower_actions(text)
    sim = simulate_tower_plan(
        blocks=task["blocks"],
        initial_on=task["initial_on"],
        initial_holding=task.get("initial_holding"),
        target_tower=task["target_tower"],
        actions=actions,
    )
    sim["had_markdown_fence"] = had_fence
    sim["parse_error"] = parse_err
    return sim
