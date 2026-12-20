# Implementation

F01 translates the completed learning topics into independent mathematical building blocks. mechanics.py converts speed, calculates perpendicular torque and calculates rotational shaft power. thermal.py computes signed outward heat flow and advances a single temperature. degradation.py accumulates generic usage.

All functions are deterministic and have no machine state, randomness, I/O or visualization dependencies. _validation.py centralizes finite scalar checks. Tests exercise numerical examples, boundary values and invalid arguments. Runtime requires only Python's standard library.

A complete CNC simulator, calibrated load/wear laws, fault injection, telemetry, ML and autonomous interventions remain proposed future functionality. They are not implemented here.

Faiz's engineering review of the three physics modules is complete. The shared validation helper was reviewed during finalization, and the full simulation suite passed again (133/133). F01 is complete; F02 awaits separate implementation authorization.
