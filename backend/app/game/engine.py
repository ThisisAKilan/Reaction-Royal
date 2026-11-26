"""30-button visual-search puzzle generator and target selector."""

from dataclasses import dataclass
import secrets
from typing import List, Tuple

PALETTE_COLOURS: Tuple[str, ...] = (
    "RED",
    "BLUE",
    "GREEN",
    "YELLOW",
    "PURPLE",
    "ORANGE",
    "PINK",
    "CYAN",
)

GRID_COLUMNS = 6
GRID_ROWS = 5
EXPECTED_GRID_SIZE = 30

_sys_rng = secrets.SystemRandom()


@dataclass(frozen=True)
class PuzzleButton:
    button_id: str
    number: int
    colour: str
    position: int
    row: int
    column: int

    def to_dict(self) -> dict:
        return {
            "button_id": self.button_id,
            "number": self.number,
            "colour": self.colour,
            "position": self.position,
            "row": self.row,
            "column": self.column,
        }


@dataclass(frozen=True)
class GeneratedPuzzle:
    buttons: List[PuzzleButton]
    target_button: PuzzleButton

    def grid_dicts(self) -> List[dict]:
        return [b.to_dict() for b in self.buttons]


def _is_sequential(numbers: List[int]) -> bool:
    """Return True if numbers are monotonically ascending/descending or contain long step-1 runs."""
    if len(numbers) < 2:
        return False
    ascending = all(numbers[i] <= numbers[i + 1] for i in range(len(numbers) - 1))
    descending = all(numbers[i] >= numbers[i + 1] for i in range(len(numbers) - 1))
    if ascending or descending:
        return True
    # Also reject runs of 5+ consecutive +1 or -1 values
    run = 1
    for i in range(1, len(numbers)):
        if abs(numbers[i] - numbers[i - 1]) == 1 and (
            i < 2 or (numbers[i] - numbers[i - 1]) == (numbers[i - 1] - numbers[i - 2])
        ):
            run += 1
            if run >= 5:
                return True
        else:
            run = 1
    return False


def generate_round_puzzle(
    grid_size: int = EXPECTED_GRID_SIZE,
    min_number: int = 1,
    max_number: int = 99,
) -> GeneratedPuzzle:
    """
    Generate a 30-button visual-search grid with:
    - All 8 colours represented across the grid
    - No duplicate (colour, number) pairs
    - Non-sequential, cryptographically shuffled numbers and positions
    - Exactly one valid target selected from the generated buttons
    """
    if grid_size != EXPECTED_GRID_SIZE:
        raise ValueError(f"Reaction Royale requires exactly {EXPECTED_GRID_SIZE} buttons.")
    available_numbers = max_number - min_number + 1
    if available_numbers * len(PALETTE_COLOURS) < grid_size:
        raise ValueError("Number range is too small to generate 30 unique colour-number pairs.")

    # Ensure balanced colour distribution across the 8 palette colours
    colours: List[str] = list(PALETTE_COLOURS) * 3  # 24 slots
    colours.extend(_sys_rng.choice(PALETTE_COLOURS) for _ in range(grid_size - len(colours)))
    _sys_rng.shuffle(colours)

    # First pick unique (colour, number) pairs, intentionally allowing some shared numbers across different colours
    chosen_pairs: List[Tuple[str, int]] = []
    seen_pairs: set[Tuple[str, int]] = set()

    # Reserve a few shared decoy numbers if range allows so players must match BOTH colour and number
    candidate_numbers = list(range(min_number, max_number + 1))
    for colour in colours:
        while True:
            if len(chosen_pairs) >= 4 and len(chosen_pairs) < 10 and _sys_rng.random() < 0.45:
                # Pick a number already used with a DIFFERENT colour to create authentic visual search decoys
                num = _sys_rng.choice(chosen_pairs)[1]
            else:
                num = _sys_rng.choice(candidate_numbers)
            pair = (colour, num)
            if pair not in seen_pairs:
                seen_pairs.add(pair)
                chosen_pairs.append(pair)
                break

    # Shuffle positions until numbers are non-sequential
    for _ in range(25):
        _sys_rng.shuffle(chosen_pairs)
        if not _is_sequential([p[1] for p in chosen_pairs]):
            break

    # Generate unique unpredictable button IDs
    used_ids: set[str] = set()
    buttons: List[PuzzleButton] = []
    for pos, (colour, number) in enumerate(chosen_pairs):
        while True:
            bid = f"btn_{secrets.token_hex(4)}"
            if bid not in used_ids:
                used_ids.add(bid)
                break
        row = pos // GRID_COLUMNS
        col = pos % GRID_COLUMNS
        buttons.append(
            PuzzleButton(
                button_id=bid,
                number=number,
                colour=colour,
                position=pos,
                row=row,
                column=col,
            )
        )

    target_button = _sys_rng.choice(buttons)
    return GeneratedPuzzle(buttons=buttons, target_button=target_button)
