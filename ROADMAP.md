<!-- PLACEMENT: circulation-safe -->
# Roadmap

Dates are targets, not promises. Each row ships only when its gate passes; the gates and their predicates are registered in the paper (https://doi.org/10.5281/zenodo.23393632) and sealed before any read.

| Version | Contents | Gate | Target |
| --- | --- | --- | --- |
| 0.1.0 | `yarrow.hexmath` v0.1; the paper's checker; regeneration and mutation tests | Structural checks pass; tables regenerate byte-for-byte | Released 15 Oct 2026 |
| 0.2.0 | `yarrow.schema` v0.2; `yarrow.seal` v0.2; `yarrow.escalate` contract draft v0.2; `yarrow.tiepolicy` v0.1 | Review by a second engineer; the rulings the draft modules named are recorded; every new check has a mutation test | December 2026 |
| 0.3 | Schema v0.3 (the escalation target, with the five resolver kinds); integration example in one existing agent runtime; replay-log format documented | Integration test in the runtime; replay log reconstructs a session | Early 2027 |
| 0.4 | Release of the evaluation components after the first pre-registered read: reproduction instructions, the read's code and sealed configuration revealed | The read has run and is published, whatever it shows | After the first read (planned for March 2027) |
| `yarrow-s1` | The routing model's weights | Its registered gate, release checks and the base model's licence | Only if the gate passes |
| `yarrow-tai` | The decision-timing instrument | Its registered validation, with held-out items released under the stated withholding | Deferred: the first reads use existing public benchmarks instead |

## Settled for 0.2.0

- **Escalation resolvers (DQ-15).** An escalation names its resolver: evidence, deliberation, a more capable model, a trusted model or a person. One that needs authority is resolved only by a person; model review is recorded as model review and never counts as human authority.
- **Evidence versus action (Hexis plan ruling 32).** A read-only retrieval the harness performs is evidence and may be requested from any state; anything with an effect outside the agent's context is an action. The manifest declares which is which.
- **Ties (Hexis plan ruling 33).** The rule in `yarrow.tiepolicy`.

## Open design questions

1. **When an escalation needs authority.** `yarrow.escalate` takes the flag from whoever opens the escalation. Where a harness derives it (a role-conflict signal, the tool manifest, or the decision artefact) is to be stated before the harness claims the guarantee.
2. **Decision validity before action, recovery after restart, and the mapping of runtime events to turns.** Raised by an external engineering review; to be settled before any general guarantee is claimed.

## Release policy for evaluation material

Code ships under Apache 2.0 and documents under CC BY 4.0, with two time-limited withholdings: held-out evaluation items are hash-committed at sealing and released on regeneration or twelve months after first use, whichever is first; pre-registered thresholds are sealed before each read and published with their derivation after it.
