# F01 decisions

- Use non-negative mechanical magnitudes; signed rotational dynamics are deferred.
- Use Kelvin, W, J/K and seconds in thermal functions. Zero Kelvin is accepted as the absolute boundary; negative inputs and computed temperatures are rejected.
- Generation must be non-negative; removal is signed outward heat flow, allowing surroundings to heat the system.
- Use explicit Euler without clamping or automatic step selection. Caller owns numerical stability and parameter calibration.
- Usage uses caller-defined units with matching rate/time units. It never implies measured wear or repair.
- Reject non-finite inputs and outputs, booleans and non-real scalar types. Use a private validation helper to keep policies consistent.
- Prefer the standard library at runtime; Pytest is a development dependency. No final machine parameters or shared contracts are established.
- Engineering review accepted the F01 scalar equations and shared `_validation.py` helper. The final full-suite rerun passed all 133 tests. F01 is complete; F02 may be planned but requires separate implementation authorization and joint approval for shared contracts.
