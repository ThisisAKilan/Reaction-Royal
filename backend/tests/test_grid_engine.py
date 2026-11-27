"""Unit tests for the 40-button visual-search puzzle generator."""

from app.game.engine import EXPECTED_GRID_SIZE, PALETTE_COLOURS, _is_sequential, generate_round_puzzle


def test_grid_has_exact_40_buttons_and_valid_metadata():
    puzzle = generate_round_puzzle()
    assert len(puzzle.buttons) == EXPECTED_GRID_SIZE == 40

    button_ids = {b.button_id for b in puzzle.buttons}
    assert len(button_ids) == 40

    positions = [b.position for b in puzzle.buttons]
    assert positions == list(range(40))

    pairs = {(b.colour, b.number) for b in puzzle.buttons}
    assert len(pairs) == 40, "Duplicate (colour, number) combinations are forbidden"

    for b in puzzle.buttons:
        assert b.colour in PALETTE_COLOURS
        assert 1 <= b.number <= 99
        assert 0 <= b.row < 5
        assert 0 <= b.column < 8


def test_exactly_one_valid_target_in_grid():
    for _ in range(25):
        puzzle = generate_round_puzzle()
        matching = [
            b
            for b in puzzle.buttons
            if b.colour == puzzle.target_button.colour and b.number == puzzle.target_button.number
        ]
        assert len(matching) == 1
        assert matching[0].button_id == puzzle.target_button.button_id


def test_numbers_are_not_sequential_and_rounds_differ():
    p1 = generate_round_puzzle()
    p2 = generate_round_puzzle()
    nums1 = [b.number for b in p1.buttons]
    nums2 = [b.number for b in p2.buttons]
    assert not _is_sequential(nums1)
    assert not _is_sequential(nums2)
    assert nums1 != nums2 or [b.colour for b in p1.buttons] != [b.colour for b in p2.buttons]
