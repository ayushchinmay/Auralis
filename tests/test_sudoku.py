from base64 import b64decode
from hashlib import sha256
from io import BytesIO
from pathlib import Path
from random import Random
import re
from unittest import TestCase
from unittest.mock import Mock

from skyfall.audit import public_row
from skyfall.ollama import ProbeError
from skyfall.sudoku import PRACTICE, Receipt, exchange, explain_step, generate, move_plan, practice_request, proposal, request, sheet, solve, walkthrough
from skyfall.voice import grammar_frame, vocabulary


SOLUTION = "534678912672195348198342567859761423426853791713924856961537284287419635345286179"
KEY = "a"*64


class SudokuTests(TestCase):
    def test_walkthrough_only_fills_blanks_after_uniqueness(self):
        status, steps = walkthrough(PRACTICE, lambda: None)
        self.assertEqual(status, "unique")
        grid = list(PRACTICE)
        for i, digit, explanation in steps:
            self.assertEqual(grid[i], "0")
            self.assertIn(f"Row {i//9+1}, column {i%9+1}", explanation)
            self.assertIn(digit, explanation)
            grid[i] = digit
        self.assertEqual("".join(grid), SOLUTION)
        for grid, status in (("0"*81, "ambiguous"), ("1"*81, "invalid"), (SOLUTION, "complete")):
            self.assertEqual(walkthrough(grid, lambda: None), (status, ()))

    def test_stop_while_explaining(self):
        check = Mock(side_effect=[None]*5 + [InterruptedError()])
        with self.assertRaises(InterruptedError):
            walkthrough(PRACTICE, check)

    def test_board_and_ambiguous_puzzles(self):
        self.assertEqual(solve(PRACTICE), ("unique", SOLUTION))
        self.assertEqual(solve(SOLUTION), ("complete", SOLUTION))
        self.assertEqual(solve("0"*81), ("ambiguous", None))
        self.assertEqual(solve(PRACTICE, budget=2), ("limit", None))
        self.assertEqual(solve(PRACTICE[:2]+"1"+PRACTICE[3:]), ("invalid", None))
        for invalid in (None, "1"*81, "0"*82, "0"*80+"\n", "0"*80+"２"):
            self.assertEqual(solve(invalid), ("invalid", None))

    def test_missing_digit_position_rejected_before_branching(self):
        # Every empty cell accepts several digits, but row one has no place for 9.
        grid = "100000000000900000000000900090000000000090000000000090009000000000009000000000009"
        self.assertEqual(solve(grid, budget=1), ("invalid", None))

    def test_sparse_board_under_bounded_search(self):
        puzzle = "000000012000000003002300400001800005060070800000009000008500000900040500470006000"
        solution = "839465712146782953752391486391824675564173829287659341628537194913248567475916238"
        self.assertEqual(solve(puzzle, budget=8000), ("unique", solution))
        self.assertEqual(solve(puzzle, budget=100), ("limit", None))
        check = Mock(side_effect=[None, ProbeError("tabs_cancelled")])
        with self.assertRaisesRegex(ProbeError, "tabs_cancelled"):
            solve(puzzle, check)

    def test_generated_clues_have_one_independently_verified_completion(self):
        # A separate cell-by-cell search checks the exact-cover implementation.
        peers = [{j for j in range(81) if i//9 == j//9 or i%9 == j%9 or
                  (i//27, i%9//3) == (j//27, j%9//3)} for i in range(81)]

        def completions(grid):
            if "0" not in grid:
                yield grid
                return
            options, i = min(((set("123456789") - {grid[j] for j in peers[i]}, i)
                              for i, digit in enumerate(grid) if digit == "0"), key=lambda pair: len(pair[0]))
            for digit in options:
                yield from completions(grid[:i] + digit + grid[i+1:])

        boards = [generate(lambda: None, rng=Random(seed)) for seed in range(6)]
        self.assertEqual(len(set(boards)), 6)
        self.assertNotIn(PRACTICE, boards)
        for grid in boards:
            self.assertTrue(45 <= grid.count("0") <= 51)
            expected, = completions(grid)
            self.assertEqual(solve(grid), ("unique", expected))
        for seed in (0, 1, 2):
            hard = generate(lambda: None, hard=True, rng=Random(seed))
            self.assertTrue(52 <= hard.count("0") <= 58)
            expected, = completions(hard)
            moves = move_plan(hard, expected)
            self.assertTrue(any(kind in "PLTWYDU" for _, kind in moves))
            board = list(hard)
            for i, kind in moves:
                if kind in "PLTWYDU":
                    break
                board[i] = expected[i]
            options = {i: set("123456789") - {board[j] for j in peers[i]}
                       for i in range(81) if board[i] == "0"}
            self.assertTrue(all(len(digits) > 1 for digits in options.values()))
            for house in range(9):
                start = 27*(house//3) + 3*(house%3)
                for cells in (range(9*house, 9*house+9), range(house, 81, 9),
                              [start + 9*r + c for r in range(3) for c in range(3)]):
                    for digit in "123456789":
                        self.assertNotEqual(sum(digit in options.get(i, ()) for i in cells), 1)
        with self.assertRaisesRegex(ProbeError, "tabs_cancelled"):
            generate(Mock(side_effect=[None, None, ProbeError("tabs_cancelled")]))

    def test_more_than_one_layout(self):
        # A different clue pattern with no relationship to the practice grid.
        custom = ("100007090030020008009600500005300900010080002600004000"
                  "300000010040000007007000300")
        state, result = solve(custom)
        self.assertEqual(state, "unique")
        self.assertTrue(all(c == "0" or c == v for c, v in zip(custom, result, strict=True)))
        for i in range(9):
            self.assertEqual(set(result[i::9]), set("123456789"))
            self.assertEqual(set(result[9*i:9*(i+1)]), set("123456789"))
            start = (i // 3)*27 + (i % 3)*3
            self.assertEqual({result[start+y*9+x] for y in range(3) for x in range(3)}, set("123456789"))
        for shift in (1, 3, 7):
            letters = "123456789"
            table = str.maketrans(letters, letters[shift:]+letters[:shift])
            grid = PRACTICE.translate(table)
            expected = SOLUTION.translate(table)
            self.assertEqual(solve(grid), ("unique", expected))
            self.assertEqual(proposal("step", KEY, grid, None, lambda: None, clues=grid),
                             ("unique", grid[:40]+expected[40]+grid[41:]))

    def test_preserve_user_entries(self):
        partial = SOLUTION[:5] + PRACTICE[5:]
        receipt = Receipt(KEY, partial, SOLUTION)
        self.assertEqual(proposal("undo", KEY, SOLUTION, receipt, None), ("restore", partial))
        self.assertEqual(proposal("undo", "other", SOLUTION, receipt, None), ("stale", None))
        self.assertEqual(proposal("undo", KEY, partial, receipt, None), ("stale", None))

    def test_reasons_match_every_intermediate_board(self):
        puzzle = ("100007090030020008009600500005300900010080002600004000"
                  "300000010040000007007000300")
        _, answer = solve(puzzle)
        moves = move_plan(puzzle, answer)
        self.assertEqual(moves[0], (65, "C"))
        self.assertEqual(set(kind for _, kind in moves), set("SRCBUY"))
        board = list(puzzle)

        def houses(i):
            row, col = divmod(i, 9)
            start = row//3*27 + col//3*3
            return (range(row*9, row*9+9), range(col, 81, 9),
                    [start + r*9 + c for r in range(3) for c in range(3)])

        for i, kind in moves:
            choices = {j: set("123456789") - {board[k] for group in houses(j) for k in group}
                       for j in range(81) if board[j] == "0"}
            digit = answer[i]
            self.assertIn(digit, choices[i])
            if kind == "S":
                self.assertEqual(choices[i], {digit})
            elif kind == "Y":
                from skyfall.sudoku import _deduction
                chain = _deduction(board)[2].cells
                self.assertTrue(3 <= len(chain) <= 6)
                self.assertEqual(len(set(chain)), len(chain))
                # Enumerate both alternatives at every link independently.
                from itertools import product
                self.assertTrue(all(len(choices[k]) == 2 for k in chain))
                assignments = [digits for digits in product(*(choices[k] for k in chain))
                               if all(x != y for x, y in zip(digits, digits[1:]))]
                self.assertTrue(assignments)
                self.assertTrue(all(any(b in group for group in houses(a))
                                    for a, b in zip(chain, chain[1:])))
                ends = set.intersection(*({d[0], d[-1]} for d in assignments))
                self.assertTrue(ends)
                reduced = {j: opts.copy() for j, opts in choices.items()}
                for j in choices.keys() - set(chain):
                    if all(any(j in group for group in houses(end)) for end in (chain[0], chain[-1])):
                        reduced[j] -= ends
                self.assertTrue(reduced[i] == {digit} or any(
                    [j for j in group if digit in reduced.get(j, ())] == [i] for group in houses(i)))
            elif kind == "U":
                for j, options in choices.items():
                    self.assertGreater(len(options), 1)
                    for group in houses(j):
                        for option in options:
                            self.assertTrue(any(k != j and option in choices.get(k, ()) for k in group))
            else:
                group = houses(i)["RCB".index(kind)]
                self.assertEqual([j for j in group if digit in choices.get(j, ())], [i])
            prior = "".join(board)
            board[i] = digit
            self.assertIn(f"→ {digit}.", explain_step(Receipt(KEY, prior, "".join(board))))
        self.assertEqual("".join(board), answer)

    def test_elimination_hints(self):
        # Exercise both directions of locked digits and X-Wings, plus reserved sets.
        for grid, index, digit, kind, proof in (
            ("907810600001500709006972041300790204002600900009201030274180090003409172190327400",
             74, "5", "L", "In row 8, 8 must fall in box 7."),
            ("907810600001560709006972041308795204002638900009241030274186090003459172195327400",
             44, "7", "P", "r1c9 and r7c9 reserve 3 and 5 in column 9."),
            ("000064310053007060016000000567002004380079006000050000600780001175040000008021670",
             72, "9", "L", "In box 1, 4 must fall in column 1."),
            ("074910620006040190891236547049000702765492831000000904900864205600023409402109306",
             31, "8", "W", "For 8, row 1 and row 2 must use column 6 and column 9. Only one place remains for 8 in row 4."),
            ("020500000051607203347082500000078105000005604005300072030020458080050020502800009",
             45, "4", "W", "For 4, column 3 and column 4 must use row 4 and row 8. Only one place remains for 4 in column 1."),
            ("006000200170028369820006104000600040000010500507009000000092003001030000050860700",
             54, "7", "T", "r7c2, r7c3, r7c7 reserve 4, 6, 8 in row 7. Only 7 remains here."),
        ):
            with self.subTest(index=index):
                expected = grid[:index] + digit + grid[index+1:]
                self.assertEqual(proposal("step", KEY, grid, None, Mock(), clues=grid), ("unique", expected))
                self.assertEqual(move_plan(grid, expected), [(index, kind)])
                proc = self.helper("clues "+grid+"\nverified", grid)
                status, report, receipt = exchange(proc, "hint", None, False, Mock())
                self.assertEqual((status, report.index, receipt), ("hint", index, None))
                self.assertIn(proof, report.detail)
                self.assertEqual(proc.stdin.getvalue(), f"inspect\nhint {index:02d} {digit}{kind}\n".encode())

    def test_contradiction_hint_uses_only_forced_steps_on_a_scratch_board(self):
        from skyfall.sudoku import _deduction
        grid = "030462000786315942412978365001739000000841700070526003100687500000190080000250001"
        index, kind, proof = _deduction(grid)
        self.assertEqual((index, kind, solve(grid)[1][index]), (78, "D", "6"))
        board = list(grid)
        for pos, cell in enumerate(proof.cells):
            row, col = divmod(cell, 9)
            used = {value for j, value in enumerate(board)
                    if j//9 == row or j%9 == col or (j//27, j%9//3) == (row//3, col//3)}
            available = set("123456789") - used
            self.assertEqual(board[cell], "0")
            if pos == 0:
                self.assertEqual(available, {"4", "6"})
                board[cell] = "4"
            elif pos == len(proof.cells)-1:
                self.assertFalse(available)
            else:
                self.assertEqual(len(available), 1)
                board[cell] = available.pop()
        for preview in (True, False):
            proc = self.planning("verified", grid, grid)
            status, report, receipt = exchange(proc, "hint", None, preview, Mock())
            self.assertEqual((status, report.index, receipt), ("hint", 78, None))
            message = "verify" if preview else "hint 78 6D 786277447971"
            self.assertEqual(proc.stdin.getvalue(), f"inspect\n{message}\n".encode())

    def test_chain_hint_transmits_only_the_verified_path_and_preview_stays_passive(self):
        for grid, move, path in (
                ("100857493534129678009643521005300980013080702600004135300000010041030007007000300",
                 "47 8Y", "192847"),
                ("162857493534129678009643521005300980013080702608004135306000010041030007007000300",
                 "76 6Y", "356258493941")):
            for preview in (True, False):
                proc = self.helper("clues "+grid+"\nverified", grid)
                status, report, receipt = exchange(proc, "hint", None, preview, Mock())
                self.assertEqual((status, report.index, receipt), ("hint", int(move[:2]), None))
                self.assertIn("Either end rules out", report.detail)
                message = "verify" if preview else f"hint {move} {path}"
                self.assertEqual(proc.stdin.getvalue(), f"inspect\n{message}\n".encode())

    def test_chain_requires_linked_pairs_and_a_common_peer(self):
        from skyfall.sudoku import _chain
        one, two, three, four = (1 << digit for digit in range(1, 5))
        options = dict.fromkeys(range(81), 0x3fe)
        options.update({0: one | two, 4: two | three, 40: three | one, 36: one | four})
        self.assertEqual(_chain(options)[:2], (36, "Y"))
        for changed in ({4: two | three | four}, {4: 0x3fe, 25: two | three},
                        {36: 0x3fe, 63: one | four}):
            self.assertIsNone(_chain(options | changed))

    def test_extra_candidate_breaks_elimination(self):
        from skyfall.sudoku import _patterns
        # Start with unrestricted candidates everywhere except the named cells.
        all_digits = 0x3fe
        options = dict.fromkeys(range(81), all_digits)
        one, two, three, four = (1 << digit for digit in range(1, 5))
        options.update({0: one | two, 3: two | three, 6: one | three, 8: one | four})
        self.assertEqual(_patterns(options)[:2], (8, "T"))
        options[6] |= 1 << 5
        self.assertIsNone(_patterns(options))

        options = dict.fromkeys(range(81), all_digits)
        for row in (0, 5):
            for col in range(9):
                if col not in (2, 7):
                    options[9 * row + col] ^= one
        options[20] = one | four
        self.assertEqual(_patterns(options)[:2], (20, "W"))
        options[45] |= one
        self.assertIsNone(_patterns(options))

    def test_exact_intent_only(self):
        self.assertEqual(request("Solve this Sudoku in Edge", "msedge.exe"), "solve")
        self.assertEqual(request("Next Sudoku move", "chrome.exe"), "step")
        self.assertEqual(request("Undo Sudoku", "chrome.exe"), "undo")
        for phrase in ("Do not solve Sudoku", "solve Sudoku then submit", "solve Sudoku in Edge",
                       "solve password game", "finish sudoku\n", "next sudoku move then submit"):
            self.assertIsNone(request(phrase, "chrome.exe"))
        self.assertIsNone(request("Solve Sudoku", "fake.exe"))
        self.assertIsNone(practice_request("Open Sudoku https://example.org"))
        self.assertEqual(practice_request("open sudoku "+PRACTICE.replace("0", ".")), PRACTICE)
        for image in ("chrome.exe", "msedge.exe"):
            words = vocabulary(False, ask=True, browser=image)
            self.assertEqual(request(words["solve this sudoku"], image), "solve")
            self.assertLessEqual(len(grammar_frame(words)), 72*1024+4)

    def test_offline_sheet_is_pinned_and_inert(self):
        body = b64decode(sheet().split(",")[1])
        self.assertEqual(body.count(b"<input "), 81)
        self.assertNotIn(b"<script", body)
        self.assertIn(b"default-src 'none'", body)
        normalized = re.sub(rb"class=s0 readonly value=[1-9]", b"class=d0 maxlength=1", body)
        self.assertIn(sha256(normalized).hexdigest(), Path("skyfall/Sudoku.cs").read_text())
        with self.assertRaises(ValueError):
            sheet("<script>alert(1)</script>")

    def helper(self, status="done 51", grid=PRACTICE):
        return Mock(stdout=BytesIO(f"ready {KEY} {grid}\n{status}\n".encode()), stdin=BytesIO(),
                    wait=Mock(return_value=0))

    def planning(self, status="done 51", grid=PRACTICE, clues=PRACTICE):
        return self.helper(f"clues {clues}\n{status}", grid)

    def test_player_entry_cannot_disambiguate_the_fixed_puzzle(self):
        clues = PRACTICE[:20] + "0" + PRACTICE[21:]
        self.assertEqual(solve(clues)[0], "ambiguous")
        self.assertEqual(solve(PRACTICE)[0], "unique")
        for task in ("solve", "step"):
            for preview in (True, False):
                for grid in (PRACTICE, SOLUTION):
                    proc = self.planning("verified", grid, clues)
                    status, report, receipt = exchange(proc, task, None, preview, Mock())
                    self.assertEqual((status, report.index, receipt), ("ambiguous", 10, None))
                    self.assertIn("Row 2, column 2 can be 7 or 8", report.detail)
                    mark = b"verify" if preview else b"choice 10 78"
                    self.assertEqual(proc.stdin.getvalue(), b"plan\ninspect\n"+mark+b"\n")
            for mask in ("9"*81, "broken", ""):
                proc = self.planning(clues=mask)
                self.assertEqual(exchange(proc, task, None, False, Mock()), ("stale", 0, None))
                self.assertEqual(proc.stdin.getvalue(), b"plan\nstop\n")

    def test_ambiguous_explanation_requires_an_unchanged_board(self):
        clues = PRACTICE[:20] + "0" + PRACTICE[21:]
        for task in ("hint", "check", "step", "solve"):
            proc = self.planning("changed 0", clues=clues)
            self.assertEqual(exchange(proc, task, None, False, Mock()), ("stale", 0, None))
            self.assertNotIn(b"fill", proc.stdin.getvalue())

    def test_review_uses_only_clues_and_never_edits(self):
        receipt = object()
        wrong = PRACTICE[:2]+"1"+PRACTICE[3:]
        for task in ("step", "solve", "hint", "check"):
            plan = task in ("step", "solve")
            proc = self.planning("verified", wrong)
            status, report, saved = exchange(proc, task, receipt, False, Mock())
            self.assertEqual((status, report.index, saved), ("mistake", 2, receipt))
            self.assertIn("Row 1, column 3", report.detail)
            self.assertEqual(proc.stdin.getvalue(), (b"plan\n" if plan else b"") + b"inspect\nreview 02\n")

    def test_corrections_only_do_not_fill_blanks_and_can_resume(self):
        wrong = PRACTICE[:2] + "1" + SOLUTION[3] + PRACTICE[4:40] + "1" + PRACTICE[41:]
        first = wrong[:2] + SOLUTION[2] + wrong[3:]
        corrected = first[:40] + SOLUTION[40] + first[41:]
        self.assertEqual(request("Fix Sudoku mistakes", "msedge.exe"), "correct")
        self.assertIsNone(request("Fix Sudoku mistakes then submit", "chrome.exe"))
        self.assertIsNone(request("Do not fix Sudoku mistakes", "chrome.exe"))
        preview = self.helper("clues "+PRACTICE, wrong)
        status, report, receipt = exchange(preview, "correct", None, True, Mock())
        self.assertEqual((status, receipt), ("unique", None))
        self.assertIn("replace: 2", report.detail)
        self.assertEqual(preview.stdin.getvalue(), b"inspect\nstop\n")
        proc = self.helper("clues "+PRACTICE+"\nchanged 1", wrong)
        status, count, partial = exchange(proc, "correct", None, False, Mock())
        self.assertEqual(proc.stdin.getvalue(), f"correct\nkeep {SOLUTION} 02X40X\n".encode())
        self.assertEqual((status, count, partial.after), ("changed", 1, first))
        self.assertTrue(partial.repaired and partial.unfinished)
        resume = self.helper("clues "+PRACTICE+"\ndone 1", first)
        status, count, receipt = exchange(resume, "resume", partial, False, Mock())
        self.assertEqual((status, count, receipt.before, receipt.after), ("corrected", 1, wrong, corrected))
        self.assertEqual(receipt.after.count("0"), wrong.count("0"))
        clean = self.helper("clues "+PRACTICE, corrected)
        status, report, saved = exchange(clean, "correct", receipt, False, Mock())
        self.assertEqual((status, saved), ("checked", receipt))
        self.assertEqual(clean.stdin.getvalue(), b"correct\nstop\n")
        undo = self.helper("done 2", corrected)
        self.assertEqual(exchange(undo, "undo", saved, False, Mock()), ("undone", 2, None))
        self.assertEqual(undo.stdin.getvalue(), f"back {wrong}\n".encode())
        ambiguous = self.helper("clues "+"0"*81, wrong)
        self.assertEqual(exchange(ambiguous, "correct", None, False, Mock()), ("ambiguous", 0, None))
        self.assertEqual(ambiguous.stdin.getvalue(), b"correct\nstop\n")

    def test_explicit_repair_and_exact_restore(self):
        from skyfall.puzzle_window import request as named
        self.assertEqual(named("Fix and solve Sudoku in Chrome").action, "Fix and solve")
        self.assertIsNone(named("Fix and solve Sudoku in Chrome then submit"))
        self.assertIsNone(request("do not fix and solve Sudoku", "chrome.exe"))
        self.assertEqual(request("fix and solve my sudoku", "msedge.exe"), "repair")
        # Two mistakes and a correct digit in the fourth column.
        wrong = PRACTICE[:2] + "1" + SOLUTION[3] + PRACTICE[4:40] + "1" + PRACTICE[41:]
        proc = self.helper("clues "+PRACTICE, wrong)
        status, report, receipt = exchange(proc, "repair", None, True, Mock())
        self.assertEqual((status, receipt), ("unique", None))
        self.assertIn("replace: 2", report.detail)
        self.assertIn("fill: 48", report.detail)
        self.assertEqual(proc.stdin.getvalue(), b"inspect\nstop\n")
        proc = self.helper("clues "+PRACTICE+"\ndone 50", wrong)
        status, count, receipt = exchange(proc, "repair", None, False, Mock())
        self.assertEqual((status, count, receipt.before, receipt.after), ("repaired", 50, wrong, SOLUTION))
        self.assertTrue(proc.stdin.getvalue().startswith(f"repair\nmend {SOLUTION} 02X40X".encode()))
        undo = self.helper("done 50", SOLUTION)
        self.assertEqual(exchange(undo, "undo", receipt, False, Mock()), ("undone", 50, None))
        self.assertEqual(undo.stdin.getvalue(), f"back {wrong}\n".encode())
        stale = self.helper("", PRACTICE)
        self.assertEqual(exchange(stale, "undo", receipt, False, Mock()), ("stale", 0, receipt))
        self.assertEqual(stale.stdin.getvalue(), b"stop\n")

    def test_repair_refuses_ambiguous_or_inconsistent_clues(self):
        for clues, expected in [("0"*81, "ambiguous"), ("9"*81, "stale"), ("", "stale")]:
            proc = self.helper("clues "+clues, SOLUTION)
            self.assertEqual(exchange(proc, "repair", None, False, Mock()), (expected, 0, None))
            self.assertEqual(proc.stdin.getvalue(), b"repair\nstop\n")

    def test_partial_repair_preserves_original_for_resume_and_undo(self):
        wrong = PRACTICE[:40] + "1" + PRACTICE[41:]
        corrected = PRACTICE[:40] + SOLUTION[40] + PRACTICE[41:]
        proc = self.helper("clues "+PRACTICE+"\nchanged 1", wrong)
        status, count, partial = exchange(proc, "repair", None, False, Mock())
        self.assertEqual((status, count, partial.after), ("changed", 1, corrected))
        self.assertTrue(partial.repaired and partial.unfinished)
        for task in ("solve", "repair", "resume"):
            proc = self.helper("clues "+PRACTICE+"\n"+"done 50", corrected)
            _, count, receipt = exchange(proc, task, partial, False, Mock())
            self.assertEqual((count, receipt.before, receipt.after), (50, wrong, SOLUTION))
            self.assertTrue(receipt.repaired)
            undo = self.helper("changed 1", SOLUTION)
            _, _, rest = exchange(undo, "undo", receipt, False, Mock())
            self.assertTrue(rest.repaired)
            self.assertEqual(rest.before, wrong)

    def test_hint_and_preview(self):
        for task, preview, status, command in (("hint", False, "hint", b"hint 40 5S"),
                                               ("hint", True, "hint", b"verify"),
                                               ("check", False, "checked", b"checked"),
                                               ("check", True, "checked", b"verify")):
            proc = self.helper("clues "+PRACTICE+"\nverified")
            result, report, saved = exchange(proc, task, None, preview, Mock())
            self.assertEqual((result, saved), (status, None))
            self.assertIn("No changes made", report.detail)
            self.assertEqual(proc.stdin.getvalue(), b"inspect\n"+command+b"\n")

    def test_completed_board_has_a_passive_check_result_only_outside_preview(self):
        for preview, command in ((True, b"verify"), (False, b"checked")):
            proc = self.helper("clues "+PRACTICE+"\nverified", SOLUTION)
            self.assertEqual(exchange(proc, "check", None, preview, Mock()), ("complete", 0, None))
            self.assertEqual(proc.stdin.getvalue(), b"inspect\n"+command+b"\n")

    def test_changed_during_clean_check_never_confirms_or_edits(self):
        proc = self.helper("clues "+PRACTICE+"\nchanged 0")
        self.assertEqual(exchange(proc, "check", None, False, Mock()), ("stale", 0, None))
        self.assertEqual(proc.stdin.getvalue(), b"inspect\nchecked\n")

    def test_unverified_reviews_never_show_a_hint(self):
        for clues, reply, status in (("0"*81, "verified", "ambiguous"), (PRACTICE, "changed", "stale"),
                                     ("9"*81, "verified", "stale"), ("broken", "", "stale")):
            proc = self.helper("clues "+clues+"\n"+reply)
            result, report, receipt = exchange(proc, "hint", None, False, Mock())
            self.assertEqual((result, receipt), (status, None))
            if status == "ambiguous":
                self.assertIn("fixed clues", report.detail)
            else:
                self.assertEqual(report, 0)
            self.assertNotIn(b"fill", proc.stdin.getvalue())

    def test_preview_abstention_and_cancel_send_no_writes(self):
        for grid, preview, state in [(PRACTICE, True, "unique"), ("0"*81, False, "ambiguous"),
                                     (SOLUTION, False, "complete")]:
            proc = self.planning("verified", grid, grid)
            self.assertEqual(exchange(proc, "solve", None, preview, Mock())[0], state)
            if state == "ambiguous":
                self.assertTrue(proc.stdin.getvalue().startswith(b"plan\ninspect\nchoice "))
            else:
                self.assertEqual(proc.stdin.getvalue(), b"plan\nstop\n")
        proc = self.helper()
        with self.assertRaises(ProbeError):
            exchange(proc, "solve", None, False, Mock(side_effect=ProbeError("tabs_cancelled")))
        self.assertEqual(proc.stdin.getvalue(), b"")

    def test_stop_records_only_verified_prefix(self):
        proc = self.planning("batch 8\nchanged 8")
        cancelled = [False]

        def guard():
            if cancelled[0]:
                raise ProbeError("tabs_cancelled")

        def stop(count, total):
            cancelled[0] = True
            self.assertEqual((count, total), (8, 51))

        state, count, receipt = exchange(proc, "solve", None, False, guard, stop)
        self.assertEqual((state, count), ("changed", 8))
        self.assertEqual(receipt.before, PRACTICE)
        self.assertEqual(receipt.after.count("0"), 43)
        self.assertTrue(proc.stdin.getvalue().endswith(b"\nstop\n"))
        self.assertEqual(proposal("undo", KEY, receipt.after, receipt, None), ("restore", PRACTICE))

    def test_no_false_completion_or_shared_grid(self):
        for status in ("done 11", "done 52", "changed 51", "batch 8\nbatch 8", "secret", "done 51 extra"):
            self.assertEqual(exchange(self.planning(status), "solve", None, False, Mock())[0], "changed")
        self.assertEqual(public_row(dict(event="sudoku", status="solved", grid=SOLUTION, key=KEY)),
                         dict(event="sudoku", status="verified"))

    def test_explicit_resume_rejects_changes_before_focus(self):
        self.assertEqual(request("Resume Sudoku", "msedge.exe"), "resume")
        self.assertIsNone(request("Resume Sudoku then solve", "chrome.exe"))
        _, _, first = exchange(self.planning("changed 3"), "solve", None, False, Mock())
        changed = first.after[:2] + SOLUTION[2] + first.after[3:]
        for receipt, grid in ((None, first.after), (first, changed),
                              (Receipt(KEY, PRACTICE, first.after), first.after),
                              (Receipt("b"*64, PRACTICE, first.after, True, False, "solve"), first.after),
                              (Receipt(KEY, PRACTICE, first.after, True, False, "repair"), first.after)):
            accept = Mock()
            proc = self.planning("done 48", grid)
            self.assertEqual(exchange(proc, "resume", receipt, False, Mock(), accept=accept),
                             ("stale", 0, receipt))
            accept.assert_not_called()
            self.assertEqual(proc.stdin.getvalue(), b"stop\n")

    def test_resume_keeps_only_same_board_interrupted_edits_in_one_undo(self):
        proc = self.planning("changed 3")
        _, _, first = exchange(proc, "solve", None, False, Mock())
        self.assertTrue(proc.stdin.getvalue().startswith(f"plan\nfill {SOLUTION} 40S37S43S".encode()))
        self.assertTrue(first.unfinished)
        _, _, second = exchange(self.planning("changed 5", first.after), "resume", first, False, Mock())
        _, _, final = exchange(self.planning("done 43", second.after), "solve", second, False, Mock())
        self.assertEqual(final, Receipt(KEY, PRACTICE, SOLUTION))
        for previous in (Receipt("b"*64, PRACTICE, second.after, True), first,
                         Receipt(KEY, PRACTICE, second.after)):
            _, _, separate = exchange(self.planning("done 43", second.after), "solve", previous, False, Mock())
            self.assertEqual(separate.before, second.after)
