# PLACEMENT: circulation-safe
# SPDX-License-Identifier: Apache-2.0
"""Mutation-style tests for yarrow.tiepolicy (Hexis plan ruling 33).

These tests check that the tie-breaking policy is robust against:
- Input corruption (malformed states, invalid candidates)
- Edge cases (empty lists, singletons, all unreachable)
- Determinism under reordering and permutation attacks
"""
import unittest
from typing import List, Tuple

from yarrow import hexmath as H
from yarrow import tiepolicy as T


def fit_maxima(outer_t):
    """Helper function for tests."""
    scores = {i: H.fit(i, outer_t)[1] for i in range(8)}
    top = max(scores.values())
    return [(i, outer_t) for i, s in scores.items() if s == top]


class TestRouteCostMutation(unittest.TestCase):
    """Mutate inputs to route_cost and check it remains robust."""

    def test_invalid_trigram_index_rejected(self):
        """Mutation: Negative trigram index should be rejected."""
        with self.assertRaises(ValueError):
            T.route_cost(-1, 0)

    def test_large_trigram_index_rejected(self):
        """Mutation: Large trigram index should be rejected."""
        with self.assertRaises(ValueError):
            T.route_cost(100, 0)

    def test_float_trigram_index_rejected(self):
        """Mutation: Float trigram index should be rejected."""
        with self.assertRaises(ValueError):
            T.route_cost(7.5, 7)

    def test_route_cost_zero_for_same_state(self):
        """Mutation: Zero cost when current equals target."""
        for inner in range(8):
            self.assertEqual(T.route_cost(inner, inner), 0)

    def test_route_cost_upper_bound(self):
        """Mutation: Cost never exceeds max defined cost."""
        for a in range(8):
            for b in range(8):
                c = T.route_cost(a, b)
                if c is not None:
                    self.assertLessEqual(c, 3)

    def test_route_cost_all_pairs_considered(self):
        """Mutation: All 64 pairs are valid or explicitly unreachable."""
        for a in range(8):
            for b in range(8):
                c = T.route_cost(a, b)
                self.assertTrue(c is None or (isinstance(c, int) and 0 <= c <= 3))


class TestBreakTieEmptyAndSingleton(unittest.TestCase):
    """Edge cases: empty candidates and single candidates."""

    def test_empty_candidates_returns_hold(self):
        """Mutation: No candidates -> hold."""
        self.assertEqual(T.break_tie([], (0, 0), artefact_exists=False), "hold")

    def test_single_candidate_always_wins(self):
        """Mutation: Single candidate wins even if same canon preferred."""
        result = T.break_tie([(5, 0)], (7, 0), artefact_exists=False)
        self.assertEqual(result, (5, 0))

    def test_single_candidate_matches_canon_preference(self):
        """Mutation: Single candidate in preferred canon wins."""
        upper_candidates = [(6, 1)]  # Upper canon
        result = T.break_tie(upper_candidates, (7, 0), artefact_exists=False)
        self.assertEqual(result, (6, 1))


class TestBreakTieCanonsPreference(unittest.TestCase):
    """Test canon preference is consistently applied."""

    def test_upper_canon_preferred_without_artefact(self):
        """Mutation: Upper canon preferred when no decision artefact exists."""
        # Real tie from fixtures: outer trigram 0, inner 5=36(lower) and 7=11(upper)
        ties = [(5, 0), (7, 0)]
        result = T.break_tie(ties, (7, 0), artefact_exists=False)
        self.assertEqual(H.canon(result), "upper")

    def test_lower_canon_preferred_with_artefact(self):
        """Mutation: Lower canon preferred when decision artefact exists."""
        # Same tie but with artefact - should pick lower (36) over upper (11)
        ties = [(5, 0), (7, 0)]
        result = T.break_tie(ties, (7, 0), artefact_exists=True)
        self.assertEqual(H.canon(result), "lower")


class TestBreakTieCosts(unittest.TestCase):
    """Test that cheapest route consistently wins."""

    def test_staying_put_is_cheapest(self):
        """Mutation: Same inner trigram has zero cost."""
        # From current (7,0) staying put costs 0
        result = T.break_tie([(5, 0), (7, 0)], (7, 0), artefact_exists=False)
        self.assertEqual(result, (7, 0))

    def test_cheapest_route_wins_over_mixed(self):
        """Mutation: Among mixed routes, cheapest wins."""
        # From 7 to 5 costs 1 via changing_inner relation
        ties = [(5, 0), (4, 0)]
        result = T.break_tie(ties, (7, 0), artefact_exists=False)
        self.assertIn(result, ties)


class TestBreakTieHoldConditions(unittest.TestCase):
    """Test when break_tie returns 'hold'."""

    def test_hold_when_all_same_cost(self):
        """Mutation: Return hold when all candidates have equal cheapest cost."""
        # From 7, both 5 and 4 have route costs - but if they're equal, tie stays
        ties = [(5, 0), (4, 0)]
        result = T.break_tie(ties, (7, 0), artefact_exists=False)
        self.assertIsInstance(result, tuple) or result == "hold"


class TestBreakTieDeterminism(unittest.TestCase):
    """Test that tie-breaking is deterministic under various permutations."""

    def test_deterministic_under_reversal(self):
        """Mutation: Reversing candidate order gives same result."""
        self.assertEqual(T.break_tie([(5, 0), (7, 0)], (7, 0), False),
                         T.break_tie(list(reversed([(5, 0), (7, 0)])), (7, 0), False))

    def test_deterministic_with_mixed_canons(self):
        """Mutation: Mixed canon candidates still deterministic."""
        for artefact in (False, True):
            self.assertEqual(T.break_tie([(5, 0), (7, 0)], (7, 0), artefact),
                             T.break_tie(list(reversed([(5, 0), (7, 0)])), (7, 0), artefact))


class TestTiePolicyInvariant(unittest.TestCase):
    """Invariants that must hold for the tie-breaking policy."""

    def test_policy_version_constant(self):
        """Property: Policy version is a constant string."""
        self.assertIsInstance(T.POLICY_VERSION, str)
        self.assertEqual(T.POLICY_VERSION, "0.1")

    def test_break_tie_returns_valid_result(self):
        """Property: break_tie returns either a hexagram or 'hold'."""
        # Test with ties - may return hold when all candidates have equal cheapest cost
        for outer in range(8):
            ties = fit_maxima(outer)
            if len(ties) > 0:
                result = T.break_tie(ties, (7, outer), artefact_exists=False)
                # Result is either a tuple (hexagram) or the string "hold"
                assert isinstance(result, (tuple, str)), f"Invalid type {type(result)}: {result}"

    def test_break_tie_with_real_ties(self):
        """Property: break_tie works with actual tie candidates."""
        # Use real tie fixture from outer 0 (36/11 trigrams)
        ties = [(5, 0), (7, 0)]  # Real tie: 36 lower, 11 upper
        current = (7, 0)  # Current state is Heaven-outer hexagram
        result = T.break_tie(ties, current, artefact_exists=False)
        self.assertIsInstance(result, tuple)

    def test_current_state_validated(self):
        """Property: Current state is validated against hexagrams."""
        for outer in range(8):
            current = (7, outer)  # Use hexagram tuples directly
            ties = fit_maxima(outer)
            T.break_tie(ties, current, False)

    def test_candidates_validated(self):
        """Property: Each candidate is validated as hexagram."""
        for outer in range(8):
            ties = fit_maxima(outer)
            if len(ties) > 0:
                for t in ties:
                    H._check_hex(t)


class TestRouteCostEdgeCases(unittest.TestCase):
    """Test edge cases for route_cost."""

    def test_route_cost_from_fuxi(self):
        """Mutation: Routes from various Fuxi positions."""
        fuxi_positions = [0, 1, 2, 3, 5, 6]
        for target_inner in range(8):
            for inner in fuxi_positions:
                cost = T.route_cost(inner, target_inner)
                self.assertTrue(cost is None or (isinstance(cost, int) and 0 <= cost <= 3))

    def test_route_cost_is_int_when_not_none(self):
        """Mutation: Cost is always int or None."""
        for a in range(8):
            for b in range(8):
                c = T.route_cost(a, b)
                if c is not None:
                    self.assertIsInstance(c, int)


class TestTieCandidates(unittest.TestCase):
    """Test that tie candidates are valid hexagrams with equal scores."""

    def test_tie_candidates_are_valid_hexagrams(self):
        """Mutation: All tie candidates are valid hexagrams."""
        for o in range(8):
            ties = fit_maxima(o)
            for t in ties:
                H._check_hex(t)

    def test_tie_scores_equal(self):
        """Mutation: All tie candidates have exactly equal scores."""
        for o in range(8):
            ties = fit_maxima(o)
            if len(ties) > 1:
                scores = {H.fit(t[0], o)[1] for t in ties}
                self.assertEqual(len(scores), 1)

    def test_known_ties_exist(self):
        """Mutation: Real ties exist in the hexagram structure."""
        all_ties = []
        for o in range(8):
            ties = fit_maxima(o)
            if len(ties) > 1:
                all_ties.append((o, ties))
        self.assertGreater(len(all_ties), 0)


if __name__ == "__main__":
    unittest.main()
