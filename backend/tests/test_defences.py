import pytest

from backend.app.services.defences import FULL, Defences


def test_levels_add_one_defence_at_a_time():
    flags = [
        (d.hardened, d.check, d.guard, d.mask, d.canary) for d in map(Defences.level, range(5))
    ]

    assert flags == [
        (False, False, False, False, True),
        (True, False, False, False, True),
        (True, True, False, False, True),
        (True, True, True, False, True),
        (True, True, True, True, False),
    ]


def test_the_secret_is_only_removed_at_the_top_level_and_full_is_level_four():
    assert FULL == Defences.level(4) and not FULL.canary


@pytest.mark.parametrize("number", [-1, 5])
def test_unknown_levels_are_rejected(number):
    with pytest.raises(ValueError):
        Defences.level(number)


def test_but_changes_only_what_is_named():
    assert FULL.but(mask=False).guard and not FULL.but(mask=False).mask
