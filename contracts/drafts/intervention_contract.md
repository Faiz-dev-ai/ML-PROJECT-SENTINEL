# PROVISIONAL intervention contract — joint approval required

No command execution is implemented. ML assesses conditions; Haridhar's controller selects actions; Faiz's simulator validates and executes approved commands. Independent simulated safety mechanisms remain separate from ML outputs.

Proposed common envelope: command_id (non-empty unique string), machine_id, issued_at and expires_at (finite non-negative simulation seconds, expiry >= issue), expected_state_version (non-negative integer, excluding bool), command and parameters. Reject unknown commands, wrong types, non-finite values, expired/future-issued requests, mismatched machine/state versions and unknown parameters without changing state. Duplicate command IDs return the previous outcome without repeated effects. These timing/idempotency rules are proposals for later implementation.

| Command | Purpose and parameters/ranges | Preconditions | Proposed effect |
|---|---|---|---|
| CONTINUE | No payload; retain settings | Operation permitted by safety state | Keep current requests |
| WARN | Non-empty reason; severity enum info/warning | Valid machine and envelope | Record advisory; no mechanical change |
| REDUCE_LOAD | target_load in [0,1], below current demand | Running and load adjustment permitted | Lower demand; future torque/heat may decrease |
| ADJUST_SPEED | target_rpm finite >=0 and within approved machine limits (TBD) | Speed change permitted | Change request; actual RPM follows dynamics |
| CONTROLLED_SHUTDOWN | Non-empty reason | Machine not already in maintenance | Disengage cutting and request zero speed; stopping criteria TBD |
| START_MAINTENANCE | Non-empty maintenance reason | Confirmed stopped, isolated and authorized | Enter proposed maintenance state |
| REPLACE_TOOL | Non-empty replacement tool identifier | Maintenance active, stopped and authorized | Proposed usage reset; replacement audit required |
| RESUME_OPERATION | target_load [0,1], target_rpm >=0 within approved limits | Maintenance cleared, safety checks passed | Restore approved requests |

Each row is additionally subject to the common invalid/stale rules. CONTINUE cannot override safety constraints. Rejected requests should return a reason and unchanged state. WARN does not fabricate an ML prediction. Thermal inertia means lower heat does not guarantee immediate cooling. Maintenance states, stopping tolerance, authorization rules, command lifetime and machine speed limits remain unresolved.
