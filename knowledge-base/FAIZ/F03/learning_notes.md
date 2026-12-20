# F03 learning notes

Machine configuration describes fixed coefficients; MachineState holds changing actual RPM, Kelvin temperature and active cutting minutes. Operating commands are requested load and RPM; Environment holds ambient Kelvin. None of these use AI4I product type or feature encodings.

Lifecycle: OFFLINE → RUNNING with start; RUNNING → STOPPING with stop; STOPPING → OFFLINE when endpoint RPM is at or below a positive tolerance. STOPPING disengages cutting immediately and requests zero RPM, while F02's first-order law continues speed decay and F01 thermal balance continues cooling/heating. A 1 RPM tolerance is illustrative, configurable and not a physical failure threshold. Exact zero is a numerical snap, so the last interval's temperature is approximate.

Machine.step constructs F02 OperatingInputs, calls calculate_step and persists the returned immutable state and derived quantities only after successful calculation. Zero time leaves state unchanged. The current-step power uses endpoint speed; temperature uses heat removal at the old temperature. These are the inherited F02 discretization assumptions.

SimulationClock counts elapsed simulation seconds, independent of wall time. SimulationManager previews every machine and the next clock value before committing all; this prevents a later failed calculation from partially advancing earlier machines. It does not provide concurrency control for threads, which are outside F03.

Active usage increases only during positive-demand cutting in RUNNING, at elapsed seconds/60. It does not model AI4I process-cycle wear increments. The manager and machines are deterministic, but the illustrative coefficients do not represent a calibrated industrial machine.
