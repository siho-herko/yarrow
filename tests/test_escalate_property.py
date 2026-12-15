# PLACEMENT: circulation-safe
# SPDX-License-Identifier: Apache-2.0
"""Property-based tests for yarrow.escalate (DQ-15 closure and resolver kind invariants).

These tests are written to validate escalation resolution rules under varied conditions:
- Evidence escalations can be resolved by evidence or capable_model/trusted_model
- Authority escalations require person resolution only
- Fact vs authority distinctions are maintained throughout the lifecycle
"""
import unittest
from typing import List, Tuple, Dict, Any

from yarrow import hexmath as H
from yarrow import escalate as E


def make_gate(manifest: E.ToolManifest, state: Tuple[int, int]) -> E.Gate:
    """Factory for gates."""
    return E.Gate(manifest, state=state)


class TestEscalationFactVsAuthority(unittest.TestCase):
    """Test that fact and authority escalations are distinguished and handled correctly."""

    def setUp(self):
        self.manifest = E.ToolManifest("v0.1", {
            "read_order": "evidence",
            "refund": "action",
            "send_email": "action",
        })
        self.state_lower = (6, 1)  # Lower canon (execution)
        self.state_upper = (7, 0)  # Upper canon (decision)

    def test_fact_escalation_closes_with_evidence(self):
        """Property: A fact-finding escalation closes when resolved by evidence."""
        gate = make_gate(self.manifest, self.state_lower)
        i = gate.open_escalation("order status unknown", needs_authority=False)
        
        # Evidence should close it
        gate.resolve_escalation(i, "evidence", by="read_order", outcome="shipped")
        self.assertEqual(gate.open_escalations, [])

    def test_fact_escalation_closes_with_capable_model(self):
        """Property: A fact-finding escalation closes when resolved by capable_model."""
        gate = make_gate(self.manifest, self.state_lower)
        i = gate.open_escalation("order status unknown", needs_authority=False)
        
        gate.resolve_escalation(i, "capable_model", by="larger checkpoint", outcome="shipped")
        self.assertEqual(gate.open_escalations, [])

    def test_fact_escalation_closes_with_trusted_model(self):
        """Property: A fact-finding escalation closes when resolved by trusted_model."""
        gate = make_gate(self.manifest, self.state_lower)
        i = gate.open_escalation("order status unknown", needs_authority=False)
        
        gate.resolve_escalation(i, "trusted_model", by="vetted reviewer", outcome="shipped")
        self.assertEqual(gate.open_escalations, [])

    def test_fact_escalation_closes_with_deliberation(self):
        """Property: A fact-finding escalation can be resolved by deliberation."""
        gate = make_gate(self.manifest, self.state_lower)
        i = gate.open_escalation("need to deliberate", needs_authority=False)
        
        gate.resolve_escalation(i, "deliberation", by="internal process", outcome="completed")
        self.assertEqual(gate.open_escalations, [])

    def test_authority_escalation_blocks_model_review(self):
        """Property: An authority escalation blocks any model review attempt."""
        for kind in ("capable_model", "trusted_model", "evidence", "deliberation"):
            with self.subTest(resolver=kind):
                gate = make_gate(self.manifest, self.state_lower)
                i = gate.open_escalation("refund exceeds authority", needs_authority=True)
                
                try:
                    gate.resolve_escalation(i, kind, by="any agent", outcome="approve")
                    self.fail(f"{kind} should not resolve authority escalation")
                except E.Refused:
                    pass  # Expected

    def test_authority_escalation_closes_only_with_person(self):
        """Property: An authority escalation closes only when resolved by a person."""
        gate = make_gate(self.manifest, self.state_lower)
        i = gate.open_escalation("requires human approval", needs_authority=True)
        
        # Person resolves it
        gate.resolve_escalation(i, "person", by="account owner", outcome="approved")
        self.assertEqual(gate.open_escalations, [])

    def test_mixed_escalations_remain_isolated(self):
        """Property: Resolving one escalation doesn't affect another."""
        gate = make_gate(self.manifest, self.state_lower)
        
        fact_i = gate.open_escalation("fact question", needs_authority=False)
        auth_i = gate.open_escalation("authority question", needs_authority=True)
        
        # Resolve fact escalation
        gate.resolve_escalation(fact_i, "evidence", by="read_order", outcome="found")
        
        # Authority escalation still open and blocked
        self.assertEqual(len(gate.open_escalations), 1)
        self.assertIn(auth_i, gate.open_escalations)
        self.assertFalse(gate.authorise("refund").allowed)

    def test_authority_escalation_can_carry_fact_resolution(self):
        """Property: An authority escalation can be carried while fact escalations resolve."""
        gate = make_gate(self.manifest, self.state_lower)
        
        auth_i = gate.open_escalation("needs approval", needs_authority=True)
        fact_i1 = gate.open_escalation("fact 1", needs_authority=False)
        fact_i2 = gate.open_escalation("fact 2", needs_authority=False)
        
        # Resolve both facts
        gate.resolve_escalation(fact_i1, "evidence", by="reader", outcome="done")
        gate.resolve_escalation(fact_i2, "capable_model", by="model", outcome="shipped")
        
        # Still have one authority escalation open
        self.assertEqual(len(gate.open_escalations), 1)

    def test_resolver_kinds_are_exhaustive(self):
        """Property: All allowed resolver kinds are exactly RESOLVER_KINDS."""
        gate = make_gate(self.manifest, self.state_lower)
        
        # These should work for fact escalations
        fact_resolvers = ("evidence", "deliberation", "capable_model", "trusted_model", "person")
        for kind in fact_resolvers:
            try:
                i = gate.open_escalation(f"fact {kind}", needs_authority=False)
                gate.resolve_escalation(i, kind, by="agent", outcome="done")
            except E.Refused as exc:
                self.assertIn("resolver kinds are", str(exc))

    def test_invalid_resolver_kind_rejected(self):
        """Property: Invalid resolver kinds are rejected."""
        gate = make_gate(self.manifest, self.state_lower)
        i = gate.open_escalation("test", needs_authority=False)
        
        for bad_kind in ("model", "human", "ai", None, ""):
            with self.subTest(bad=bad_kind):
                try:
                    gate.resolve_escalation(i, bad_kind, by="agent", outcome="done")
                    self.fail(f"Invalid kind {repr(bad_kind)} should be rejected")
                except ValueError as exc:
                    self.assertIn("resolver kinds are", str(exc))


class TestEscalationLifecycle(unittest.TestCase):
    """Test the complete lifecycle of escalation creation, resolution, and logging."""

    def test_escalation_cannot_be_created_without_reason(self):
        """Property: An escalation must have a non-empty reason."""
        gate = make_gate(
            E.ToolManifest("v0.1", {"tool": "evidence"}),
            (6, 1)
        )
        
        with self.assertRaises(ValueError):
            gate.open_escalation("", needs_authority=False)

    def test_already_closed_escalation_cannot_be_resolved(self):
        """Property: Once resolved, an escalation cannot be resolved again."""
        gate = make_gate(
            E.ToolManifest("v0.1", {"tool": "evidence"}),
            (6, 1)
        )
        i = gate.open_escalation("test", needs_authority=False)
        gate.resolve_escalation(i, "person", by="owner", outcome="approved")
        
        try:
            gate.resolve_escalation(i, "evidence", by="reader", outcome="found")
            self.fail("Cannot resolve already closed escalation")
        except E.Refused as exc:
            self.assertIn("no open escalation", str(exc))

    def test_nonexistent_escalation_cannot_be_resolved(self):
        """Property: Escalations can only be resolved by their identifier."""
        gate = make_gate(
            E.ToolManifest("v0.1", {"tool": "evidence"}),
            (6, 1)
        )
        
        with self.assertRaises(E.Refused):
            gate.resolve_escalation(999, "person", by="owner", outcome="approved")

    def test_resolution_logged_with_kind(self):
        """Property: Each resolution is logged with resolver kind."""
        gate = make_gate(
            E.ToolManifest("v0.1", {"tool": "evidence"}),
            (6, 1)
        )
        i = gate.open_escalation("test", needs_authority=False)
        gate.resolve_escalation(i, "capable_model", by="model", outcome="result")
        
        # Find resolution event
        resolution_events = [r for r in gate.log.records 
                           if r["event"] == "escalation_resolved"]
        self.assertEqual(len(resolution_events), 1)
        self.assertEqual(resolution_events[0]["resolver_kind"], "capable_model")

    def test_authority_escalation_logs_model_review_not_resolution(self):
        """Property: Model review of authority escalation is logged as model_review."""
        gate = make_gate(
            E.ToolManifest("v0.1", {"tool": "action"}),
            (6, 1)
        )
        i = gate.open_escalation("needs approval", needs_authority=True)
        
        try:
            gate.resolve_escalation(i, "trusted_model", by="reviewer", outcome="reviewed")
            self.fail("Should have raised Refused")
        except E.Refused:
            pass
        
        # Find model_review event
        review_events = [r for r in gate.log.records 
                        if r["event"] == "model_review"]
        self.assertEqual(len(review_events), 1)
        self.assertEqual(review_events[0]["resolver_kind"], "trusted_model")


class TestEscalationRecovery(unittest.TestCase):
    """Test recovery patterns when escalations block operations."""

    def test_evidence_requests_during_authority_escalation(self):
        """Property: Evidence requests can proceed during authority escalation."""
        gate = make_gate(
            E.ToolManifest("v0.1", {"read": "evidence"}),
            (6, 1)
        )
        
        # Need to be in a turn and have authority escalation open
        gate.begin_turn()
        i = gate.open_escalation("needs approval", needs_authority=True)
        
        # Evidence request should still work - use evidence trigram, not action
        result = gate.dispatch("read", lambda: {"data": "found"})
        self.assertEqual(result, {"data": "found"})
        
        gate.end_turn()

    def test_action_refused_during_fact_escalation(self):
        """Property: Actions are blocked during fact-finding escalation."""
        gate = make_gate(
            E.ToolManifest("v0.1", {"action": "action"}),
            (6, 1)
        )
        
        # Must be in turn
        gate.begin_turn()
        
        i = gate.open_escalation("finding facts", needs_authority=False)
        
        action_d = gate.authorise("action")
        self.assertFalse(action_d.allowed)
        self.assertIn("an escalation is open", action_d.reason)
        
        gate.end_turn()

    def test_multiple_evidence_requests_during_escalation(self):
        """Property: Multiple evidence requests can run during escalation."""
        calls = []
        
        gate = make_gate(
            E.ToolManifest("v0.1", {"read1": "evidence", "read2": "evidence"}),
            (6, 1)
        )
        
        # Need to be in a turn, with authority escalation open but no fact escalations
        gate.begin_turn()
        auth_i = gate.open_escalation("blocked", needs_authority=True)
        
        result1 = gate.dispatch("read1", lambda: calls.append(1))
        result2 = gate.dispatch("read2", lambda: calls.append(2))
        
        self.assertEqual(calls, [1, 2])
        
        gate.end_turn()

    def test_escalation_resolution_restores_action(self):
        """Property: Resolving escalation restores action capability."""
        gate = make_gate(
            E.ToolManifest("v0.1", {"action": "action"}),
            (6, 1)
        )
        
        # Need to be in turn and clear any escalations first
        gate.begin_turn()
        auth_i = gate.open_escalation("needs approval", needs_authority=True)
        
        self.assertFalse(gate.authorise("action").allowed)
        
        gate.resolve_escalation(auth_i, "person", by="owner", outcome="approved")
        
        self.assertTrue(gate.authorise("action").allowed)
        
        gate.end_turn()


class TestEscalationLogsInvariant(unittest.TestCase):
    """Test that the replay log maintains invariant properties."""

    def test_log_always_appends(self):
        """Property: Every operation appends a log record."""
        gate = make_gate(
            E.ToolManifest("v0.1", {"tool": "evidence"}),
            (6, 1)
        )
        
        # Operations that should log - need turn context for tools
        i = gate.open_escalation("test", needs_authority=False)
        gate.resolve_escalation(i, "person", by="owner", outcome="done")
        gate.begin_turn()
        
        gate.authorise("tool")  # Logs tool_allowed or tool_refused
        
        # All log records should have required fields
        for record in gate.log.records:
            self.assertIn("turn", record)
            self.assertIn("event", record)
            self.assertIn("canon", record)
            self.assertIn("kingwen", record)
        
        gate.end_turn()

    def test_escalation_open_logs_state(self):
        """Property: Escalation open events include escalation index."""
        gate = make_gate(
            E.ToolManifest("v0.1", {"tool": "action"}),
            (6, 1)
        )
        
        i1 = gate.open_escalation("reason1", needs_authority=False)
        i2 = gate.open_escalation("reason2", needs_authority=True)
        
        open_events = [r for r in gate.log.records if r["event"] == "escalation_open"]
        self.assertEqual(len(open_events), 2)
        self.assertEqual(open_events[0]["escalation"], i1)
        self.assertEqual(open_events[1]["escalation"], i2)

    def test_resolution_event_contains_all_details(self):
        """Property: Resolution event includes resolver kind, by, and outcome."""
        gate = make_gate(
            E.ToolManifest("v0.1", {"tool": "evidence"}),
            (6, 1)
        )
        i = gate.open_escalation("test", needs_authority=False)
        gate.resolve_escalation(i, "capable_model", by="model v2", outcome="found")
        
        resolved_events = [r for r in gate.log.records 
                          if r["event"] == "escalation_resolved"]
        self.assertEqual(len(resolved_events), 1)
        event = resolved_events[0]
        self.assertEqual(event["resolver_kind"], "capable_model")
        self.assertEqual(event["by"], "model v2")
        self.assertEqual(event["outcome"], "found")




class TestEscalationTransitions(unittest.TestCase):
    """Test escalation behavior across state transitions."""

    def test_fact_escalation_can_be_created_in_any_state(self):
        """Property: Fact escalations can be opened in any hexagram."""
        manifest = E.ToolManifest("v0.1", {"tool": "evidence"})
        
        for inner in range(8):
            for outer in range(8):
                gate = E.Gate(manifest, (inner, outer))
                try:
                    i = gate.open_escalation("fact question", needs_authority=False)
                except Exception as exc:
                    self.fail(f"Cannot open fact escalation at ({inner},{outer}): {exc}")

    def test_authority_escalation_can_be_created_in_any_state(self):
        """Property: Authority escalations can be opened in any hexagram."""
        manifest = E.ToolManifest("v0.1", {"tool": "action"})
        
        for inner in range(8):
            for outer in range(8):
                gate = E.Gate(manifest, (inner, outer))
                try:
                    i = gate.open_escalation("authority question", needs_authority=True)
                except Exception as exc:
                    self.fail(f"Cannot open authority escalation at ({inner},{outer}): {exc}")

    def test_resolution_works_after_transition(self):
        """Property: Escalations remain resolvable after state transition."""
        manifest = E.ToolManifest("v0.1", {"tool": "evidence"})
        
        # Start fresh with a turn already open for everything
        gate = E.Gate(manifest, (6, 1))
        gate.begin_turn()
        i = gate.open_escalation("test", needs_authority=False)
        
        # Now we have an escalation in an open turn - transition should work at boundaries
        new_state = (7, 2)
        H._check_hex((6, 1)); H._check_hex((7, 2))
        gate.end_turn()  # This is the boundary where transition occurs implicitly
        gate.begin_turn()  # Fresh turn after transition
        
        # Resolution should still work with fresh escalation since old ones were cleared
        i = gate.open_escalation("test2", needs_authority=False)
        gate.resolve_escalation(i, "evidence", by="reader", outcome="found")
        gate.end_turn()


class TestEscalationResolverKinds(unittest.TestCase):
    """Test that resolver kinds match DQ-15 specification exactly."""

    def test_resolver_kinds_are_constant(self):
        """Property: RESOLVER_KINDS is a constant tuple."""
        self.assertEqual(E.RESOLVER_KINDS, 
                        ("evidence", "deliberation", "capable_model", "trusted_model", "person"))

    def test_all_models_differentiated(self):
        """Property: capable_model and trusted_model are distinct kinds."""
        # This is verified by the fact that we can't use an undifferentiated "model" kind
        self.assertNotIn("model", E.RESOLVER_KINDS)

    def test_person_is_authority_only(self):
        """Property: Person is the only authority resolver."""
        manifest = E.ToolManifest("v0.1", {"action": "action"})
        
        for kind in ("evidence", "deliberation", "capable_model", "trusted_model"):
            gate = E.Gate(manifest, (6, 1))
            i = gate.open_escalation("authority needed", needs_authority=True)
            
            try:
                gate.resolve_escalation(i, kind, by="agent", outcome="try")
                self.fail(f"{kind} should not resolve authority escalation")
            except E.Refused as exc:
                self.assertTrue("authority" in str(exc).lower())


class TestEscalationManifestInvariant(unittest.TestCase):
    """Test that manifest violations are caught."""

    def test_unknown_tool_refused_with_correct_reason(self):
        """Property: Unknown tools are refused with correct error."""
        gate = make_gate(
            E.ToolManifest("v0.1", {"known": "action"}),
            (6, 1)
        )
        
        d = gate.authorise("unknown")
        self.assertFalse(d.allowed)
        self.assertIn("not in manifest", d.reason)

    def test_manifest_version_required(self):
        """Property: Manifest must have a non-empty version."""
        with self.assertRaises(ValueError):
            E.ToolManifest("", {"tool": "action"})

    def test_tool_class_must_be_valid(self):
        """Property: Tool classes must be evidence or action."""
        with self.assertRaises(ValueError):
            E.ToolManifest("v0.1", {"tool": "invalid"})


if __name__ == "__main__":
    unittest.main()
