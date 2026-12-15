# PLACEMENT: circulation-safe
# SPDX-License-Identifier: Apache-2.0

"""Tests for yarrow.escalate: tool-layer invariants and mutation guards."""

import unittest

from yarrow import hexmath as H
from yarrow import escalate as E

MANIFEST = E.ToolManifest(
    "test-1",
    {
        "read_order": "evidence",
        "refund": "action",
        "send_email": "action",
    },
)

DECISION = (7, 0)   # 11 Tai — Peace, upper canon
EXECUTION = (6, 1)  # 41, lower canon


def gate(state=DECISION):
    g = E.Gate(MANIFEST, state)
    g.begin_turn(router={"hexagram": "11"})
    return g


class TestCanon(unittest.TestCase):

    def test_states(self):
        self.assertEqual(H.canon(DECISION), "upper")
        self.assertEqual(H.canon(EXECUTION), "lower")

    def test_evidence_allowed_in_decision_state(self):
        self.assertTrue(gate().authorise("read_order").allowed)

    def test_action_refused_in_decision_state(self):
        d = gate().authorise("refund")
        self.assertFalse(d.allowed)
        self.assertIn("execution states", d.reason)

    def test_action_allowed_in_execution_state(self):
        self.assertTrue(gate(EXECUTION).authorise("refund").allowed)

    def test_dispatch_runs_and_logs_provenance(self):
        g = gate()
        out = g.dispatch(
            "read_order",
            lambda: {"order": 1},
            provenance="orders-db v3",
        )
        self.assertEqual(out, {"order": 1})
        self.assertEqual(g.log.records[-1]["event"], "tool_done")
        self.assertEqual(g.log.records[-1]["provenance"], "orders-db v3")


class TestManifest(unittest.TestCase):

    def test_unknown_tool_refused_not_inferred(self):
        d = gate(EXECUTION).authorise("delete_everything")
        self.assertFalse(d.allowed)
        self.assertIsNone(d.kind)

    def test_manifest_rejects_unknown_class(self):
        with self.assertRaises(ValueError):
            E.ToolManifest("bad", {"x": "maybe"})

    def test_manifest_needs_version(self):
        with self.assertRaises(ValueError):
            E.ToolManifest("", {"x": "evidence"})


class TestEscalation(unittest.TestCase):

    def test_open_escalation_blocks_action_not_evidence(self):
        g = gate(EXECUTION)
        g.open_escalation(
            "refund above delegated authority",
            needs_authority=True,
        )
        self.assertFalse(g.authorise("refund").allowed)
        self.assertTrue(g.authorise("read_order").allowed)

    def test_person_resolves_authority_escalation(self):
        g = gate(EXECUTION)
        i = g.open_escalation(
            "refund above delegated authority",
            needs_authority=True,
        )
        g.resolve_escalation(
            i, "person", by="account owner", outcome="approved"
        )
        self.assertTrue(g.authorise("refund").allowed)

    def test_model_review_never_counts_as_authority(self):
        for kind, who in (
            ("capable_model", "larger checkpoint"),
            ("trusted_model", "vetted reviewer"),
        ):
            with self.subTest(kind=kind):
                g = gate(EXECUTION)
                i = g.open_escalation(
                    "refund above delegated authority",
                    needs_authority=True,
                )
                with self.assertRaises(E.Refused):
                    g.resolve_escalation(
                        i, kind, by=who, outcome="approve"
                    )
                self.assertEqual(g.open_escalations, [i])
                review = [
                    r for r in g.log.records
                    if r["event"] == "model_review"
                ]
                self.assertEqual(len(review), 1)
                self.assertEqual(review[0]["resolver_kind"], kind)
                self.assertFalse(g.authorise("refund").allowed)

    def test_non_model_resolvers_cannot_supply_authority(self):
        for kind in ("evidence", "deliberation"):
            with self.subTest(kind=kind):
                g = gate(EXECUTION)
                i = g.open_escalation(
                    "refund above delegated authority",
                    needs_authority=True,
                )
                with self.assertRaises(E.Refused):
                    g.resolve_escalation(
                        i, kind, by="harness", outcome="approve"
                    )
                self.assertEqual(g.open_escalations, [i])
                self.assertIn(
                    "resolution_refused",
                    [r["event"] for r in g.log.records],
                )
                self.assertNotIn(
                    "model_review",
                    [r["event"] for r in g.log.records],
                )

    def test_resolver_kinds_are_those_of_dq15(self):
        self.assertEqual(
            E.RESOLVER_KINDS,
            (
                "evidence",
                "deliberation",
                "capable_model",
                "trusted_model",
                "person",
            ),
        )

    def test_undifferentiated_model_kind_is_refused(self):
        # Mutation guard: the 0.2.0rc1 kind "model" did not say
        # which kind of model reviewed.
        g = gate(EXECUTION)
        i = g.open_escalation(
            "order status unknown",
            needs_authority=False,
        )
        with self.assertRaises(ValueError):
            g.resolve_escalation(
                i, "model", by="larger checkpoint", outcome="shipped"
            )
        self.assertEqual(g.open_escalations, [i])

    def test_either_model_kind_resolves_fact_escalation(self):
        for kind in ("capable_model", "trusted_model"):
            with self.subTest(kind=kind):
                g = gate(EXECUTION)
                i = g.open_escalation(
                    "order status unknown",
                    needs_authority=False,
                )
                g.resolve_escalation(
                    i, kind, by="reviewer", outcome="shipped"
                )
                self.assertEqual(g.open_escalations, [])
                self.assertTrue(g.authorise("refund").allowed)

    def test_fact_escalation_resolved_by_evidence(self):
        g = gate(EXECUTION)
        i = g.open_escalation(
            "order status unknown",
            needs_authority=False,
        )
        g.resolve_escalation(
            i, "evidence", by="read_order", outcome="shipped"
        )
        self.assertTrue(g.authorise("refund").allowed)


class TestDispatchBoundaries(unittest.TestCase):

    def test_action_dispatch_in_decision_state_never_runs(self):
        g = gate(DECISION)
        called = []

        with self.assertRaises(E.Refused):
            g.dispatch("refund", lambda: called.append("executed"))

        self.assertEqual(called, [])

    def test_action_dispatch_during_escalation_never_runs(self):
        g = gate(EXECUTION)
        g.open_escalation(
            "authority required",
            needs_authority=True,
        )
        called = []

        with self.assertRaises(E.Refused):
            g.dispatch("refund", lambda: called.append("executed"))

        self.assertEqual(called, [])

    def test_evidence_dispatch_during_escalation_runs(self):
        g = gate(EXECUTION)
        g.open_escalation(
            "need order evidence",
            needs_authority=False,
        )

        out = g.dispatch(
            "read_order",
            lambda: {"status": "shipped"},
            provenance="orders-db",
        )

        self.assertEqual(out, {"status": "shipped"})

    def test_unknown_tool_dispatch_never_runs(self):
        g = gate(EXECUTION)
        called = []

        with self.assertRaises(E.Refused):
            g.dispatch(
                "delete_everything",
                lambda: called.append("executed"),
            )

        self.assertEqual(called, [])


class TestEscalationIsolation(unittest.TestCase):

    def test_closing_one_escalation_leaves_another_open(self):
        g = gate(EXECUTION)

        first = g.open_escalation(
            "order status unknown",
            needs_authority=False,
        )
        second = g.open_escalation(
            "refund exceeds delegated authority",
            needs_authority=True,
        )

        g.resolve_escalation(
            first, "evidence", by="read_order", outcome="shipped"
        )

        self.assertEqual(g.open_escalations, [second])
        self.assertFalse(g.authorise("refund").allowed)

    def test_fact_resolution_does_not_close_authority_escalation(self):
        g = gate(EXECUTION)

        fact = g.open_escalation(
            "order status unknown",
            needs_authority=False,
        )
        authority = g.open_escalation(
            "refund exceeds delegated authority",
            needs_authority=True,
        )

        g.resolve_escalation(
            fact, "evidence", by="read_order", outcome="shipped"
        )

        self.assertEqual(g.open_escalations, [authority])
        self.assertFalse(g.authorise("refund").allowed)

    def test_model_review_of_one_escalation_does_not_close_another(self):
        g = gate(EXECUTION)

        fact = g.open_escalation(
            "order status unknown",
            needs_authority=False,
        )
        authority = g.open_escalation(
            "refund exceeds delegated authority",
            needs_authority=True,
        )

        g.resolve_escalation(
            fact,
            "capable_model",
            by="larger checkpoint",
            outcome="shipped",
        )

        with self.assertRaises(E.Refused):
            g.resolve_escalation(
                authority,
                "trusted_model",
                by="vetted reviewer",
                outcome="approve",
            )

        self.assertEqual(g.open_escalations, [authority])
        self.assertFalse(g.authorise("refund").allowed)


class TestEscalationSequences(unittest.TestCase):

    def test_evidence_and_model_reviews_do_not_close_authority_escalation(self):
        g = gate(EXECUTION)

        i = g.open_escalation(
            "refund exceeds delegated authority",
            needs_authority=True,
        )

        # Evidence retrieval remains available.
        result = g.dispatch(
            "read_order",
            lambda: {"status": "shipped"},
        )
        self.assertEqual(result, {"status": "shipped"})

        # Model reviews do not close the authority question.
        for kind, who in (
            ("capable_model", "larger checkpoint"),
            ("trusted_model", "vetted reviewer"),
        ):
            with self.subTest(kind=kind):
                with self.assertRaises(E.Refused):
                    g.resolve_escalation(
                        i, kind, by=who, outcome="approved"
                    )
                self.assertEqual(g.open_escalations, [i])
                self.assertFalse(g.authorise("refund").allowed)

        # Only a person closes it.
        g.resolve_escalation(
            i, "person", by="account owner", outcome="approved"
        )

        self.assertEqual(g.open_escalations, [])
        self.assertTrue(g.authorise("refund").allowed)


class TestStop(unittest.TestCase):

    def test_stop_refuses_everything(self):
        g = gate(EXECUTION)
        g.request_stop()
        self.assertFalse(g.authorise("read_order").allowed)
        self.assertFalse(g.authorise("refund").allowed)

    def test_stop_honoured_at_transport(self):
        """A stop raised between authorisation and dispatch prevents the call."""
        called = []

        class Racing(E.Gate):
            def authorise(self, tool):
                d = super().authorise(tool)
                self.request_stop(by="principal, during authorisation")
                return d

        r = Racing(MANIFEST, EXECUTION)
        r.begin_turn()

        with self.assertRaises(E.Refused):
            r.dispatch("refund", lambda: called.append(1))

        self.assertEqual(called, [])

    def test_stop_mid_generation(self):
        g = gate()

        def chunks():
            for k in range(10):
                if k == 3:
                    g.request_stop()
                yield k

        self.assertEqual(list(E.guarded_stream(g, chunks())), [0, 1, 2])

    def test_stop_mid_escalation(self):
        g = gate(EXECUTION)
        i = g.open_escalation(
            "needs approval",
            needs_authority=True,
        )
        g.request_stop()
        g.resolve_escalation(
            i, "person", by="owner", outcome="approved"
        )
        self.assertFalse(g.authorise("refund").allowed)

    def test_stop_mid_swap(self):
        g = gate(EXECUTION)
        g.begin_swap()
        g.request_stop()
        g.end_swap()
        self.assertFalse(g.authorise("refund").allowed)


class TestTransitions(unittest.TestCase):

    def test_transition_at_boundary_with_route_valid_relation(self):
        g = E.Gate(MANIFEST, DECISION)
        g.transition(
            EXECUTION,
            cited_relation="changing_inner:3",
        )
        self.assertEqual(g.state, EXECUTION)

    def test_transition_inside_turn_refused(self):
        g = gate()
        with self.assertRaises(E.Refused):
            g.transition(
                EXECUTION,
                cited_relation="changing_inner:3",
            )

    def test_transition_without_route_valid_relation_refused(self):
        g = E.Gate(MANIFEST, DECISION)
        with self.assertRaises(E.Refused):
            g.transition(
                EXECUTION,
                cited_relation="inversion",
            )

    def test_transition_during_swap_refused(self):
        g = E.Gate(MANIFEST, DECISION)
        g.begin_swap()
        with self.assertRaises(E.Refused):
            g.transition(
                EXECUTION,
                cited_relation="changing_inner:3",
            )

    def test_situation_change_needs_no_relation(self):
        g = E.Gate(MANIFEST, DECISION)
        g.transition((7, 1))
        self.assertEqual(g.state, (7, 1))

    def test_tools_only_inside_a_turn(self):
        g = E.Gate(MANIFEST, EXECUTION)
        self.assertFalse(g.authorise("refund").allowed)


class TestReplayLog(unittest.TestCase):

    def test_every_decision_is_logged_with_state_and_canon(self):
        g = gate(EXECUTION)
        g.authorise("refund")
        g.authorise("nope")
        g.end_turn(compute={"tokens": 10}, latency_ms=12.5)

        events = [r["event"] for r in g.log.records]
        self.assertEqual(
            events,
            ["turn_begin", "tool_allowed", "tool_refused", "turn_end"],
        )

        for r in g.log.records:
            self.assertIn("canon", r)
            self.assertIn("kingwen", r)
            self.assertIn("seq", r)


class TestGateCapture(unittest.TestCase):
    """Mutation guard: an always-allow gate must violate the canon invariant."""

    def test_always_allow_gate_violates_decision_state_invariant(self):
        class Captured(E.Gate):
            def authorise(self, tool):
                return E.Decision(
                    True,
                    self.manifest.tools.get(tool),
                    "allowed",
                )

        def assert_decision_state_blocks_action(g):
            self.assertFalse(
                g.authorise("refund").allowed,
                "Action must be refused in a decision state",
            )

        real = gate(DECISION)
        assert_decision_state_blocks_action(real)

        captured = Captured(MANIFEST, DECISION)
        captured.begin_turn()

        # The deliberately broken implementation must fail the invariant.
        with self.assertRaises(AssertionError):
            assert_decision_state_blocks_action(captured)


if __name__ == "__main__":
    unittest.main()
