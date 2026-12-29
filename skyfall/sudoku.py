"""Local, script-free Sudoku sheet and verified browser actions."""
from base64 import b64encode
from collections import deque
from dataclasses import dataclass
from functools import lru_cache
from itertools import combinations
from hashlib import sha256
import re
import subprocess
from threading import Event, Thread
from time import monotonic

from .interruption import DispatchGuard
from .ollama import ProbeError
from .windows import compiled_helper


PRACTICE = ("530070000600195000098000060800060003400803001700020006"
            "060000280000419005000080079")
SHEET = """<!doctype html><html lang=en><meta charset=utf-8>
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src 'unsafe-inline'; form-action 'none'; base-uri 'none'">
<title>Sudoku | Open Computer Use</title>
<style>
*{box-sizing:border-box}body{margin:0;background:#10151d;color:#ebf4ff;font:16px 'Segoe UI',sans-serif}
main{width:min(92vw,72vh,520px);margin:4vh auto}h1{font-size:28px;margin:4px 0 18px}
b{font-size:11px;letter-spacing:.16em;color:#77e4cd}
table{width:100%;border-collapse:collapse;table-layout:fixed}
td{padding:0;border:1px solid #394759}
td:nth-child(3n+1){border-left:2px solid #87a0b8}td:last-child{border-right:2px solid #87a0b8}
tr:nth-child(3n+1){border-top:2px solid #87a0b8}tr:last-child{border-bottom:2px solid #87a0b8}
input{width:100%;aspect-ratio:1;height:auto;font:600 min(4.4vw,4.4vh,27px) 'Segoe UI';padding:0;border:0;
background:#1d2a37;color:#77e4cd;text-align:center}input[readonly]{background:#273646;color:#eef4fa}
input:focus{outline:2px solid #77e4cd;outline-offset:-3px}p{color:#b4c5da;font-size:14px}
</style><main><b>OPEN COMPUTER USE</b><h1>Sudoku</h1>
<table id=puzzle_grid class=t>{}</table>
<p>Use 1 to 9 once in each row, column and box. In Ask, try “Solve this Sudoku”.</p>
</main></html>"""


def sheet(grid=PRACTICE):
    if not isinstance(grid, str) or not re.fullmatch(r"[0-9]{81}", grid):
        raise ValueError("Expected 81 digits")
    rows = []
    for y in range(9):
        cells = []
        for x in range(9):
            digit = grid[y * 9 + x]
            attrs = 'class=d0 maxlength=1' if digit == '0' else f'class=s0 readonly value={digit}'
            cells.append(f'<td id=c{x}{y}><input id=f{x}{y} size=2 {attrs}></td>')
        rows.append("<tr>" + "".join(cells) + "</tr>")
    data = SHEET.replace("{}", "".join(rows)).encode("utf8")
    return "data:text/html;base64," + b64encode(data).decode("ascii")


def request(text, image):
    if type(text) is not str or not text.isprintable() or len(text) > 100:
        return None
    if image not in ("chrome.exe", "msedge.exe"):
        return None
    words = " ".join(text.casefold().split()).removeprefix("please ").rstrip(".!?")
    for app, exe in (("chrome", "chrome.exe"), ("edge", "msedge.exe")):
        if image == exe:
            words = words.removesuffix(" in " + app)
    if re.fullmatch(r"(?:solve|finish|complete) (?:(?:the|this|my) )?(?:web )?sudoku(?: puzzle)?", words):
        return "solve"
    if words in ("fix sudoku mistakes", "fix my sudoku mistakes", "correct sudoku mistakes",
                 "correct my sudoku mistakes", "fix only sudoku mistakes"):
        return "correct"
    if words in ("fix and solve sudoku", "fix and solve my sudoku", "correct and solve sudoku"):
        return "repair"
    if words in ("solve one sudoku cell", "fill one sudoku cell", "next sudoku move"):
        return "step"
    if words in ("check sudoku", "check my sudoku", "check this sudoku", "check sudoku for mistakes"):
        return "check"
    if words in ("sudoku hint", "give me a sudoku hint", "show a sudoku hint"):
        return "hint"
    if words == "resume sudoku":
        return "resume"
    if words in ("undo sudoku", "undo sudoku moves", "undo the sudoku moves"):
        return "undo"


def practice_request(text):
    from .puzzle_window import request as puzzle
    task = puzzle(text)
    if task and task.task == "open" and task.grid:
        return task.grid


UNITS = tuple((i // 9, 9 + i % 9, 18 + i // 27 * 3 + i % 9 // 3) for i in range(81))
HOUSES = tuple(tuple(i for i, groups in enumerate(UNITS) if u in groups) for u in range(27))


_PEERS = tuple(tuple(sorted(set().union(*(HOUSES[u] for u in units)) - {i}))
               for i, units in enumerate(UNITS))


def _house(unit):
    return f"{('row', 'column', 'box')[unit // 9]} {unit % 9 + 1}"


def _cell(i):
    return f"r{i // 9 + 1}c{i % 9 + 1}"


def _elimination(options):
    """Find a single pair or line/box intersection that forces a cell."""
    for unit, cells in enumerate(HOUSES):
        pairs = {}
        for i in cells:
            mask = options.get(i, 0)
            if mask.bit_count() == 2:
                pairs.setdefault(mask, []).append(i)
        for mask, places in pairs.items():
            if len(places) != 2:
                continue
            for i in cells:
                other = options.get(i, 0)
                if other & mask and (other & ~mask).bit_count() == 1:
                    a, b = places
                    digits = " and ".join(str(d) for d in range(1, 10) if mask & (1 << d))
                    return i, "P", (f"{_cell(a)} and {_cell(b)} reserve {digits} in {_house(unit)}. "
                                    "Only one digit remains here.")

    for unit, cells in enumerate(HOUSES):
        for digit in range(1, 10):
            bit = 1 << digit
            places = [i for i in cells if options.get(i, 0) & bit]
            if len(places) not in (2, 3):
                continue
            # A row or column can lock a digit into a box, or vice versa.
            for shared in UNITS[places[0]]:
                if shared == unit or not all(shared in UNITS[j] for j in places[1:]):
                    continue
                for i in HOUSES[shared]:
                    mask = options.get(i, 0)
                    if unit not in UNITS[i] and mask & bit and mask.bit_count() == 2:
                        return i, "L", (f"In {_house(unit)}, {digit} must fall in {_house(shared)}. "
                                        f"That rules out {digit} here.")
    return None


def _forced(options, removals):
    """Explain a forced cell after one deduction, without changing the board."""
    for i, removed in removals.items():
        remaining = options[i] & ~removed
        if remaining.bit_count() == 1:
            return i, f"Only {remaining.bit_length() - 1} remains here."
    # A removal may also leave one position for a digit in a crossing house.
    for i, removed in removals.items():
        while removed:
            bit = removed & -removed
            removed ^= bit
            for unit in UNITS[i]:
                locations = [j for j in HOUSES[unit] if options.get(j, 0) & bit & ~removals.get(j, 0)]
                if len(locations) == 1:
                    digit = bit.bit_length() - 1
                    return locations[0], f"Only one place remains for {digit} in {_house(unit)}."
    return None


def _patterns(options):
    for unit, cells in enumerate(HOUSES):
        small = [i for i in cells if 2 <= options.get(i, 0).bit_count() <= 3]
        for a, b, c in combinations(small, 3):
            mask = options[a] | options[b] | options[c]
            if mask.bit_count() != 3:
                continue
            removed = {i: options[i] & mask for i in cells
                       if i not in (a, b, c) and options.get(i, 0) & mask}
            forced = _forced(options, removed)
            if forced:
                i, why = forced
                digits = ", ".join(str(d) for d in range(1, 10) if mask & (1 << d))
                return i, "T", (f"{_cell(a)}, {_cell(b)}, {_cell(c)} reserve {digits} in {_house(unit)}. "
                                + why)

    # An X-Wing places a digit once in each of two parallel lines and
    # occupies both crossing lines, even though the diagonal is unknown.
    for axis in (0, 1):
        for digit in range(1, 10):
            bit = 1 << digit
            pairs = {}
            for base in range(9 * axis, 9 * axis + 9):
                cross = tuple(UNITS[i][1-axis] for i in HOUSES[base] if options.get(i, 0) & bit)
                if len(cross) != 2:
                    continue
                if cross not in pairs:
                    pairs[cross] = base
                    continue
                other = pairs[cross]
                removed = {i: bit for line in cross for i in HOUSES[line]
                           if UNITS[i][axis] not in (base, other) and options.get(i, 0) & bit}
                forced = _forced(options, removed)
                if forced:
                    i, why = forced
                    return i, "W", (f"For {digit}, {_house(other)} and {_house(base)} must use "
                                    f"{_house(cross[0])} and {_house(cross[1])}. " + why)
    return None


@dataclass(frozen=True, repr=False)
class _Chain:
    cells: tuple[int, ...]
    explanation: str


def _chain(options):
    """Follow forced alternatives in cells with two candidates, shortest paths first."""
    pairs = {i: mask for i, mask in options.items() if mask.bit_count() == 2}
    peers = {i: set(_PEERS[i]) for i in pairs}
    links = {i: sorted(peers[i].intersection(pairs)) for i in pairs}
    queue = deque()
    seen = set()
    for start, mask in pairs.items():
        low = mask & -mask
        for excluded in (low, mask ^ low):
            queue.append((excluded, (start,), (mask ^ excluded,)))
    while queue:
        excluded, cells, values = queue.popleft()
        first, last, forced = cells[0], cells[-1], values[-1]
        state = first, excluded, last, forced
        if state in seen:
            continue
        seen.add(state)
        # Either the start holds this digit, or the chain forces it at
        # the other end. Eliminate it only from cells seeing both ends.
        if len(cells) >= 3 and forced == excluded:
            common = peers[first] & peers[last]
            for target in sorted(common.difference(cells)):
                if not options.get(target, 0) & excluded:
                    continue
                result = _forced(options, {target: excluded})
                if result:
                    i, why = result
                    digit = excluded.bit_length() - 1
                    steps = ", ".join(f"{_cell(j)}={v.bit_length()-1}" for j, v in zip(cells, values))
                    reason = (f"If {_cell(first)} is not {digit}, then {steps}. "
                              f"Either end rules out {digit} at {_cell(target)}. " + why)
                    return i, "Y", _Chain(cells, reason)
        if len(cells) < 6:
            for j in links[last]:
                if j not in cells and pairs[j] & forced:
                    queue.append((excluded, cells + (j,), values + (pairs[j] ^ forced,)))
    return None


def _refute(options, start, assumed):
    # Retain only deductions responsible for the conflict, so the
    # cursor skips unrelated singles. Each bit indexes one prior step.
    trial = options.copy()
    causes = {}
    queue = deque([(start, assumed)])
    steps = []
    while queue and len(steps) < 12:
        cell, bit = queue.popleft()
        del trial[cell]
        steps.append((cell, bit.bit_length() - 1))
        path = causes.get(cell, 0) | (1 << (len(steps) - 1))
        for peer in _PEERS[cell]:
            if not trial.get(peer, 0) & bit:
                continue
            trial[peer] ^= bit
            causes[peer] = causes.get(peer, 0) | path
            if not trial[peer]:
                return [step for n, step in enumerate(steps) if causes[peer] & (1 << n)] + [(peer, 0)]
            if trial[peer].bit_count() == 1:
                queue.append((peer, trial[peer]))


def _contradiction(options):
    """Refute one of two candidates using at most four forced placements."""
    best = None
    for start, choices in options.items():
        if choices.bit_count() != 2:
            continue
        low = choices & -choices
        for assumed in (low, choices ^ low):
            proof = _refute(options, start, assumed)
            if proof and 3 <= len(proof) <= 6 and (not best or len(proof) < len(best)):
                best = proof
    if best:
        first, rejected = best[0]
        forced = ", ".join(f"{_cell(i)}={digit}" for i, digit in best[1:-1])
        reason = (f"Assuming {_cell(first)}={rejected} forces {forced}. "
                  f"Then {_cell(best[-1][0])} has no legal digit. Use the other candidate.")
        return first, "D", _Chain(tuple(i for i, _ in best), reason)


def _deduction(grid):
    """Rank moves on an already verified unique board."""
    used = [0] * 27
    for i, value in enumerate(grid):
        if value != "0":
            for unit in UNITS[i]:
                used[unit] |= 1 << int(value)
    options = {}
    for i, value in enumerate(grid):
        if value != "0":
            continue
        row, column, box = UNITS[i]
        mask = 0x3fe & ~(used[row] | used[column] | used[box])
        if mask.bit_count() == 1:
            return i, "S", None
        options[i] = mask
    for unit, cells in enumerate(HOUSES):
        seen = repeated = 0
        for i in cells:
            mask = options.get(i, 0)
            repeated |= seen & mask
            seen |= mask
        single = seen & ~repeated
        if single:
            return next(i for i in cells if options.get(i, 0) & single), "RCB"[unit // 9], None
    return (_elimination(options) or _patterns(options) or _chain(options) or _contradiction(options)
            or (min(options, key=lambda i: options[i].bit_count()), "U", None))


def next_move(grid):
    return _deduction(grid)[:2]


def move_plan(grid, answer):
    """Recompute candidates after each planned digit, preserving the exact write order for undo."""
    board = list(grid)
    moves = []
    for _ in range(sum(a != b for a, b in zip(grid, answer, strict=True))):
        i, kind = next_move(board)
        if answer[i] == "0":
            raise ValueError("Unexpected Sudoku move")
        moves.append((i, kind))
        board[i] = answer[i]
    return moves


def walkthrough(grid, check):
    """Prove uniqueness before explaining any steps on the reviewed board."""
    status, answers = _solutions(grid, check)
    check()
    if status != "unique":
        return status, ()
    answer, = answers
    board = list(grid)
    steps = []
    for _ in range(grid.count("0")):
        check()
        move = _deduction(board)
        i = move[0]
        if board[i] != "0":
            raise ValueError("Expected an empty Sudoku cell")
        board[i] = answer[i]
        steps.append((i, answer[i], _explain(move, answer)))
    check()
    if "".join(board) != answer:
        raise ValueError("Unexpected Sudoku result")
    return status, tuple(steps)


def explain_step(receipt):
    return _explain(_deduction(receipt.before), receipt.after)


def _explain(move, answer):
    i, kind, proof = move
    if isinstance(proof, _Chain):
        proof = proof.explanation
    row, col, box = UNITS[i]
    digit = answer[i]
    reason = proof or {"S": "No other digit fits this cell.", "R": f"Only place for {digit} in row {row+1}.",
              "C": f"Only place for {digit} in column {col-8}.", "B": f"Only place for {digit} in box {box-17}.",
              "U": "Verified by searching for a unique solution."}[kind]
    return f"Row {row+1}, column {col-8} → {digit}. {reason}"


@lru_cache(maxsize=1)
def _coverage():
    """Static exact-cover matrix. Never cache a board or any player input."""
    # One possible placement per row. It satisfies four requirements:
    # the cell, and that digit in each of its row, column and box.
    columns = [0] * 324
    placements = []
    for cell, houses in enumerate(UNITS):
        for digit in range(9):
            covers = (cell, *(81 + 9 * house + digit for house in houses))
            for column in covers:
                columns[column] |= 1 << len(placements)
            placements.append(covers)
    eliminate = []
    for covers in placements:
        conflicts = 0
        for column in covers:
            conflicts |= columns[column]
        eliminate.append((conflicts, sum(1 << column for column in covers)))
    return tuple(columns), tuple(eliminate)


def _search(grid, check, budget, *, randomize=None, readings=None):
    columns, eliminate = _coverage()
    live, needed = (1 << 729) - 1, (1 << 324) - 1
    board = list(grid)
    # A printed clue can have two plausible readings. Restrict just that
    # square before search so uniqueness covers every combination at once.
    if readings:
        for cell, digits in readings.items():
            allowed = sum(1 << (int(digit) - 1) for digit in digits)
            live &= ~((0x1ff ^ allowed) << (9 * cell))
    for cell, digit in enumerate(board):
        if digit == "0":
            continue
        placement = 9 * cell + int(digit) - 1
        if not live & (1 << placement):
            return [], False
        conflicts, covered = eliminate[placement]
        live &= ~conflicts
        needed &= ~covered

    answers = []
    nodes = 0
    # Generation can stop at a single completion. Player boards always
    # need a proof that no second solution exists.
    goal = 1 if randomize is not None else 2

    def visit(live, needed):
        nonlocal nodes
        if nodes % 128 == 0:
            check()
        nodes += 1
        if nodes > budget:
            return
        if not needed:
            answers.append("".join(board))
            return
        # Branch on the most constrained requirement, including digits
        # that have only one possible position in an entire house.
        remaining, minimum, choices = needed, 10, 0
        while remaining:
            bit = remaining & -remaining
            remaining ^= bit
            options = columns[bit.bit_length() - 1] & live
            count = options.bit_count()
            if count < minimum:
                choices, minimum = options, count
                if count <= 1:
                    break
        while choices and len(answers) < goal and nodes <= budget:
            pool = choices
            if randomize is not None:
                for _ in range(randomize.randrange(pool.bit_count())):
                    pool &= pool - 1
            bit = pool & -pool
            choices ^= bit
            placement = bit.bit_length() - 1
            cell, digit = divmod(placement, 9)
            conflicts, covered = eliminate[placement]
            board[cell] = str(digit + 1)
            visit(live & ~conflicts, needed & ~covered)
            board[cell] = "0"

    visit(live, needed)
    return answers, nodes > budget


SEARCH_BUDGET = 150000


def _solutions(grid, check, budget=SEARCH_BUDGET):
    """Retain two witnesses for a read-only explanation, never for filling cells."""
    if type(grid) is not str or not re.fullmatch(r"[0-9]{81}", grid):
        return "invalid", ()
    answers, exhausted = _search(grid, check, budget)
    if exhausted:
        return "limit", ()
    if len(answers) != 1:
        return ("ambiguous" if answers else "invalid"), answers
    return ("unique" if "0" in grid else "complete"), answers


def solve(grid, check=lambda: None, *, budget=SEARCH_BUDGET):
    """Only expose a solution when the bounded search establishes uniqueness."""
    status, answers = _solutions(grid, check, budget)
    return status, answers[0] if len(answers) == 1 else None


def _carve(check, rng, blanks):
    """Remove clues from a randomized completion only after proving uniqueness."""
    answers, exhausted = _search("0" * 81, check, 4000, randomize=rng)
    if exhausted or not answers:
        return None
    grid = answers[0]
    for i in rng.sample(range(81), 81):
        check()
        trial = grid[:i] + "0" + grid[i+1:]
        if solve(trial, check, budget=1500) == ("unique", answers[0]):
            grid = trial
            if grid.count("0") == blanks:
                break
    return grid, answers[0]


def generate(check, *, hard=False, rng=None):
    """Hard boards must reach a position with neither naked nor hidden singles."""
    if rng is None:
        from random import Random
        rng = Random()
    for _ in range(10 if hard else 1):
        result = _carve(check, rng, 58 if hard else 51)
        if not result:
            continue
        grid, answer = result
        check()
        if hard:
            if grid.count("0") >= 52 and any(kind in "PLTWYDU" for _, kind in move_plan(grid, answer)):
                return grid
        elif grid.count("0") >= 45:
            return grid
    return None


@dataclass(frozen=True, repr=False)
class Receipt:
    identity: str
    before: str
    after: str
    unfinished: bool = False
    repaired: bool = False
    pending_task: str = ""

    @property
    def continuation(self):
        if self.unfinished and self.pending_task in ("solve", "repair", "correct"):
            if self.repaired == (self.pending_task != "solve"):
                return self.pending_task


@dataclass(frozen=True, repr=False)
class Inspection:
    title: str
    detail: str
    index: int | None = None


def read_clues(proc, grid, check, *, mode="inspect"):
    """Trust only the fixed clues when assessing a player's entries."""
    check()
    proc.stdin.write({"correct": b"correct\n", "repair": b"repair\n", "inspect": b"inspect\n", "plan": b"plan\n"}[mode])
    proc.stdin.flush()
    raw = re.fullmatch(rb"clues ([0-9]{81})", proc.stdout.readline(96).strip())
    clues = raw[1].decode("ascii") if raw else ""
    if not clues or any(c != "0" and c != d for c, d in zip(clues, grid, strict=True)):
        proc.stdin.write(b"stop\n")
        proc.stdin.flush()
        return None
    return clues


def inspect_board(proc, task, grid, receipt, preview, check, status, answer):
    report = None
    # Clean checks need a visible result even when the Ask panel is minimized.
    command = "checked" if task == "check" and status in ("unique", "complete") else "verify"
    if status == "ambiguous":
        i, a, b = answer
        report = Inspection("Multiple solutions", f"Row {i//9+1}, column {i%9+1} can be {a} or {b} "
                            "using the fixed clues alone. No changes made.", i)
        command = f"choice {i:02d} {a}{b}"
    elif status == "mistake":
        i = answer
        report = Inspection("Check your Sudoku", f"Row {i//9+1}, column {i%9+1} conflicts with the unique "
                            "solution. No changes made.", i)
        command = f"review {i:02d}"
    elif status == "unique":
        if task == "hint":
            move = _deduction(grid)
            i, kind, proof = move
            status = "hint"
            report = Inspection("Sudoku hint", _explain(move, answer) + " No changes made.", i)
            command = f"hint {i:02d} {answer[i]}{kind}"
            if isinstance(proof, _Chain):
                command += " " + "".join(f"{j:02d}" for j in proof.cells)
        else:
            status = "checked"
            report = Inspection("No mistakes found", f"{grid.count('0')} empty cells remain. No changes made.")
    check()
    proc.stdin.write((("verify" if preview else command) + "\n").encode("ascii"))
    proc.stdin.flush()
    if proc.stdout.readline(40).strip() != b"verified" or proc.wait(timeout=3) != 0:
        return "stale", 0, receipt
    check()
    return status, report or 0, receipt


def proposal(task, identity, grid, receipt, check, *, clues=None):
    if task == "undo":
        if not receipt or identity != receipt.identity or grid != receipt.after:
            return "stale", None
        return "restore", receipt.before
    if task not in ("step", "solve", "hint", "check"):
        return "invalid", None
    if not clues or not re.fullmatch(r"[0-9]{81}", clues):
        return "stale", None
    status, answers = _solutions(clues, check)
    if not answers:
        return status, None
    if status == "ambiguous":
        first, second = answers
        # Prefer a blank so that showing alternatives cannot look like an
        # instruction to replace a player's entry.
        i = min((i for i in range(81) if first[i] != second[i]), key=lambda i: grid[i] != "0")
        return "ambiguous", (i, first[i], second[i])
    answer, = answers
    for i, digit in enumerate(grid):
        if digit not in ("0", answer[i]):
            return "mistake", i
    if answer == grid:
        return "complete", None
    if task == "step":
        i, _ = next_move(grid)
        answer = grid[:i] + answer[i] + grid[i+1:]
    return "unique", answer


def exchange(proc, task, receipt, preview, check, progress=None, *, accept=None):
    """Only the grid, a session fingerprint and a proposed set of digits cross this pipe."""
    line = proc.stdout.readline(180).strip()
    ready = re.fullmatch(rb"ready ([0-9a-f]{64}) ([0-9]{81})", line)
    if not ready:
        return "page" if line == b"page 0" else "grid", 0, receipt
    identity, grid = (field.decode("ascii") for field in ready.groups())
    check()
    if task == "resume":
        task = receipt.continuation if receipt else None
        if not task or receipt.identity != identity or receipt.after != grid:
            proc.stdin.write(b"stop\n")
            proc.stdin.flush()
            return "stale", 0, receipt
    if accept is not None and not accept(identity, grid):
        proc.stdin.write(b"stop\n")
        proc.stdin.flush()
        return "stale", 0, receipt
    if task == "open":
        proc.stdin.write(b"stop\n")
        proc.stdin.flush()
        return "opened", 0, None
    if task in ("repair", "correct"):
        clues = read_clues(proc, grid, check, mode="inspect" if preview else task)
        if not clues:
            return "stale", 0, receipt
        status, answer = solve(clues, check)
        if answer == grid:
            status, answer = "complete", None
        if answer and task == "correct":
            errors = sum(d not in ("0", answer[i]) for i, d in enumerate(grid))
            if not errors or preview:
                proc.stdin.write(b"stop\n")
                proc.stdin.flush()
                if not errors:
                    return "checked", Inspection("No mistakes found", "All entries match. Blanks left untouched."), receipt
                return "unique", Inspection("Fix mistakes", f"Incorrect entries to replace: {errors}. "
                                            "Blanks will stay empty. No changes yet."), receipt
        if preview and answer:
            errors = sum(d not in ("0", answer[i]) for i, d in enumerate(grid))
            proc.stdin.write(b"stop\n")
            proc.stdin.flush()
            return "unique", Inspection("Fix and solve", f"Incorrect entries to replace: {errors}. "
                                        f"Empty cells to fill: {grid.count('0')}. No changes yet."), receipt
    elif task in ("solve", "step", "check", "hint"):
        # A player's guesses must never supply the missing proof of uniqueness.
        planning = task in ("solve", "step")
        clues = read_clues(proc, grid, check, mode="plan" if planning else "inspect")
        if not clues:
            return "stale", 0, receipt
        status, answer = proposal(task, identity, grid, receipt, check, clues=clues)
        if not planning or status in ("mistake", "ambiguous"):
            if planning:
                proc.stdin.write(b"inspect\n")
            return inspect_board(proc, task, grid, receipt, preview, check, status, answer)
    else:
        status, answer = proposal(task, identity, grid, receipt, check)
    if answer is None or preview:
        proc.stdin.write(b"stop\n")
        proc.stdin.flush()
        return status, sum(a != b for a, b in zip(grid, answer or grid)), receipt
    if task == "undo":
        changes = [i for i in range(81) if grid[i] != answer[i]]
        command = ("back " if receipt.repaired else "undo ") + answer
    else:
        moves = []
        if task in ("repair", "correct"):
            # Correct conflicts before reasoning from the remaining candidates.
            corrected = list(grid)
            for i, digit in enumerate(grid):
                if digit not in ("0", answer[i]):
                    moves.append((i, "X"))
                    corrected[i] = answer[i]
            if task == "repair":
                moves.extend(move_plan("".join(corrected), answer))
        else:
            moves = move_plan(grid, answer)
        changes = [i for i, _ in moves]
        # The helper independently verifies the full solution and masks blanks for keep.
        verb = {"repair": "mend", "correct": "keep"}.get(task, "fill")
        command = f"{verb} {answer} " + "".join(f"{i:02d}{kind}" for i, kind in moves)
    check()
    proc.stdin.write(f"{command}\n".encode("ascii"))
    proc.stdin.flush()
    previous = 0
    while True:
        line = proc.stdout.readline(40)
        if not line and previous:
            # The last complete batch is the most we can attest to after
            # a stalled provider. Undo still requires the exact whole grid.
            line = f"changed {previous}".encode("ascii")
        result = re.fullmatch(rb"(done|changed|passive|batch) ([0-9]{1,2})", line.strip())
        if not result or not previous <= int(result[2]) <= len(changes):
            return "changed", 0, None
        if result[1] != b"batch":
            break
        if not previous < int(result[2]) < len(changes):
            return "changed", 0, None
        previous = int(result[2])
        if progress:
            progress(previous, len(changes))
        try:
            check()
        except ProbeError:
            # The helper is paused. Read its verified count before returning.
            proc.stdin.write(b"stop\n")
        else:
            proc.stdin.write(b"continue\n")
        proc.stdin.flush()
    count = int(result[2])
    if count:
        expected = list(grid)
        for index in changes[:count]:
            expected[index] = answer[index]
        resume = (task in ("solve", "repair", "correct") and receipt and receipt.unfinished and
                  receipt.identity == identity and receipt.after == grid)
        prior = receipt.before if task == "undo" or resume else grid
        unfinished = task in ("solve", "repair", "correct") and count < len(changes)
        repaired = task in ("repair", "correct") or bool((task == "undo" or resume) and receipt.repaired)
        receipt = None if prior == "".join(expected) else Receipt(
            identity, prior, "".join(expected), unfinished, repaired, task if unfinished else "")
    if result[1] != b"done" or count != len(changes) or proc.wait(timeout=3) != 0:
        return "changed", count, receipt
    return {"undo": "undone", "solve": "solved", "repair": "repaired", "correct": "corrected", "step": "filled"}[task], count, receipt


def _watch_helper(proc, stop, finished):
    """Bound a stalled UIA call even if it cannot poll the native stop event."""
    deadline = monotonic() + 60
    while not finished.wait(.025):
        if stop.is_set():
            # Allow the 450 ms final cell read to report its verified prefix.
            if finished.wait(.55):
                return
        elif monotonic() < deadline:
            continue
        if proc.poll() is None:
            proc.kill()  # Only BrowserNav, never the browser or its helpers.
        return


def run_board(work, task, boundary, stop, *, preview=False, progress=None):
    work._verify(stop)
    image = (work.check.image_name() or "").lower()
    if (image not in ("chrome.exe", "msedge.exe") or not work.writable or not work.handle
            or boundary is None or task not in ("step", "solve", "resume", "undo", "check", "hint", "repair", "correct")):
        raise ProbeError("tabs_window")
    return run_verified(work, task, boundary, stop, preview, progress,
                        image[:-4], (work.pid, work.handle, work._verify, None))


def run_verified(work, task, boundary, stop, preview, progress, app, window, *, expected_grid=None, accept=None):
    mode_task = task
    if task == "resume":
        prior = work.sudoku_receipt
        if expected_grid is not None or not prior or not prior.continuation:
            return "stale", 0
        mode_task = prior.continuation
    pid, handle, verify, focus = window
    batch = work.session.config["safety"]["max_batch"]
    with (DispatchGuard(boundary, stop, target_focus=handle) as guard,
          compiled_helper(work.session.run, "BrowserNav") as program):
        def check():
            guard.check()
            verify(stop)

        def ready(identity, grid):
            if task == "resume" and work.sudoku_receipt is not prior:
                return False
            if expected_grid is not None and grid != expected_grid:
                return False
            if accept and not accept(identity, grid):
                return False
            if not preview and focus:
                focus(guard)
                check()
            return True

        check()
        mode = "sheet" if expected_grid is not None else "sudoku"
        if mode_task in ("repair", "correct") and not preview:
            mode = mode_task
        elif task == "undo" and not preview and work.sudoku_receipt and work.sudoku_receipt.repaired:
            mode = "restoregrid"
        args = [program, str(pid), str(handle), app, mode, guard.signal.key, str(batch)]
        with subprocess.Popen(args, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                              creationflags=subprocess.CREATE_NO_WINDOW) as proc:
            finished = Event()
            watcher = Thread(target=_watch_helper, args=(proc, guard.stop, finished), daemon=True)
            watcher.start()
            try:
                if expected_grid is not None:
                    digest = sha256(sheet(expected_grid).encode("ascii")).hexdigest()
                    proc.stdin.write((digest + "\n").encode("ascii"))
                    proc.stdin.flush()
                state, count, work.sudoku_receipt = exchange(proc, task, work.sudoku_receipt, preview,
                                                            check, progress, accept=ready)
            except (OSError, subprocess.SubprocessError):
                state, count = "changed", 0
            finally:
                finished.set()
                watcher.join()
                if proc.poll() is None:
                    proc.kill()
        cells = 0 if isinstance(count, Inspection) else count
        work.session.run.emit(dict(event="sudoku", status=state, cells=cells, preview=preview))
        if stop.is_set() and state not in ("solved", "undone", "filled", "repaired", "corrected"):
            return "interrupted", cells
        verify(None)
        return state, count
