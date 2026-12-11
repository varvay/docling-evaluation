from itertools import combinations

import pytest

from generator import pairwise
from generator.common import ALL_FORMATS

FEATURES = {
    "table": ({"format": ALL_FORMATS} | pairwise.TABLE_FACTORS, pairwise.valid),
    "list": ({"format": pairwise.LIST_FORMATS} | pairwise.LIST_FACTORS, pairwise.list_valid),
    "heading": ({"format": pairwise.HEADING_FORMATS} | pairwise.HEADING_FACTORS, pairwise.heading_valid),
    "picture": ({"format": pairwise.PICTURE_FORMATS} | pairwise.PICTURE_FACTORS, pairwise.picture_valid),
}


@pytest.mark.parametrize("feature", FEATURES)
def test_every_valid_pair_is_covered(feature):
    own, valid = FEATURES[feature]
    factors = own | pairwise.CROSSCUT_FACTORS
    rows = pairwise.covering_rows(factors, valid)
    covered = {(a, row[a], b, row[b]) for row in rows for a, b in combinations(factors, 2)}
    wanted = {(a, x, b, y) for a, b in combinations(factors, 2) for x in factors[a] for y in factors[b] if valid({a: x, b: y})}
    completable = {pair for pair in wanted if pairwise.complete(pair, factors, {pair}, valid) is not None}
    assert completable <= covered
    assert all(valid(row) for row in rows)
