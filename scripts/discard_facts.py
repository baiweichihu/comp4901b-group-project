"""Visible-information features for the v0 decision-point schema."""

from functools import lru_cache

from baseline_eff import TILE_INDEX, count_melds, counts_from_tiles, tile_type

FACTS_QUESTION = (
    " discard_facts maps each legal discard to [shanten increase, remaining improving tiles, "
    "riichi opponent seats against whom it is known genbutsu]."
)


@lru_cache(maxsize=200_000)
def shanten(counts, closed):
    from mahjong.shanten import Shanten

    return Shanten.calculate_shanten(counts, use_chiitoitsu=closed, use_kokushi=closed)


def public_information(state):
    """Count visible physical tiles and collect genbutsu from the recorded rivers."""
    discards = [{tile_type(tile) for tile in river} for river in state["discards"]]
    visible = list(state["dora_markers"])
    for river in state["discards"]:
        visible.extend(river)
    for melds in state["melds"]:
        upgraded = set()
        for meld in reversed(melds):
            tiles = meld.get("tiles")
            if not tiles:
                continue
            kind = meld["type"]
            tile = tile_type(tiles[0])
            if kind == "kakan":
                upgraded.add(tile)
            if kind == "pon" and tile in upgraded:
                upgraded.remove(tile)
            else:
                visible.extend(tiles)
    return counts_from_tiles(visible), discards


def discard_facts(sample):
    state = sample["input"]
    own = state["self"]
    hand = counts_from_tiles(state["tehai"])
    sets, _ = count_melds(state["melds"][own])
    if sum(hand) != 14 - 3 * sets:
        raise ValueError("concealed hand size disagrees with meld count")
    closed = sets == 0
    before = shanten(tuple(hand), closed)
    visible, discards = public_information(state)
    remaining = [4 - own_count - seen for own_count, seen in zip(hand, visible)]
    threats = [seat for seat, reached in enumerate(state["reach"]) if seat != own and reached]
    facts = {}
    for tile in sample["legal"]:
        normalized = tile_type(tile)
        index = TILE_INDEX[normalized]
        if not hand[index]:
            raise ValueError(f"legal discard {tile} missing from hand")
        hand[index] -= 1
        after = shanten(tuple(hand), closed)
        ukeire = 0
        # The discarded tile is still visible, now in the river.
        for draw, copies in enumerate(remaining):
            if copies <= 0:
                continue
            hand[draw] += 1
            if shanten(tuple(hand), closed) < after:
                ukeire += copies
            hand[draw] -= 1
        hand[index] += 1
        safe_seats = [seat for seat in threats if normalized in discards[seat]]
        facts[tile] = [after - before, ukeire, safe_seats]
    return facts


def conflict_options(sample, facts):
    """Return tied maximum-ukeire options and options safe against all threats."""
    state = sample["input"]
    threats = sum(reached for seat, reached in enumerate(state["reach"]) if seat != state["self"])
    if not threats:
        return set(), set()
    maximum = max(fact[1] for fact in facts.values())
    efficient = {tile for tile, fact in facts.items() if fact[1] == maximum}
    safe = {tile for tile, fact in facts.items() if len(fact[2]) == threats}
    return efficient, safe
