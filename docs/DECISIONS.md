# F01 decisions

F02-A finalization audit: equations, units, scalar validation, immutable inputs and monotonic Euler cooling policy were reviewed. No functional defects were found within the documented model scope; no logic or tests changed. The complete suite passed 282 tests. F02-A is complete independently of F02-B, which awaits Haridhar's dataset and joint contract approval. F03 is ready but requires separate authorization and must be dataset independent. Earlier review/status statements below are historical.

F02 decisions: explicit immutable parameter bundles; endpoint speed with old-temperature Euler cooling; reject cooling ratios above one; active usage in minutes requires engagement, demand and speed; spinning idle uses baseline torque, stopped uses zero. These are illustrative assumptions awaiting engineering review. Contracts remain provisional pending both engineers' approval. No F03 work authorized.

- Use non-negative mechanical magnitudes; signed rotational dynamics are deferred.
- Use Kelvin, W, J/K and seconds in thermal functions. Zero Kelvin is accepted as the absolute boundary; negative inputs and computed temperatures are rejected.
- Generation must be non-negative; removal is signed outward heat flow, allowing surroundings to heat the system.
- Use explicit Euler without clamping or automatic step selection. Caller owns numerical stability and parameter calibration.
- Usage uses caller-defined units with matching rate/time units. It never implies measured wear or repair.
- Reject non-finite inputs and outputs, booleans and non-real scalar types. Use a private validation helper to keep policies consistent.
- Prefer the standard library at runtime; Pytest is a development dependency. No final machine parameters or shared contracts are established.
- Engineering review accepted the F01 scalar equations and shared `_validation.py` helper. The final full-suite rerun passed all 133 tests. F01 is complete; F02 may be planned but requires separate implementation authorization and joint approval for shared contracts.
