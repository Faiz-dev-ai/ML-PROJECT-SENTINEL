# F02 implementation and decisions

Implemented: immutable configuration/state/input/environment dataclasses, generic running torque, exact first-order speed response, effective heat generation and a pure calculate_step interface. Reused F01 power, heat-transfer, temperature and usage functions. Existing F01 files and tests are preserved.

Calculation order: validate objects/time and cooling step; update RPM; determine cutting; derive torque, power and heat; compute removal at old temperature; Euler temperature update; accumulate active minutes; return immutable StepResult. Inputs remain constant during each interval. Endpoint speed and engagement approximate whole-step power/usage, so startup interval usage is an approximation. Even zero-duration calls validate inputs and return derived quantities, but preserve state.

Alternatives considered: a persistent Machine class was deferred to F03; inheritance per machine type is unnecessary; instantaneous speed jumps ignore actuator response; exact thermal integration would remove the linear Euler stability restriction but depart from the requested F01 reuse. A multi-node thermal model and torque-driven motor dynamics require calibration.

Decision: a spinning, disengaged spindle consumes baseline mechanical power but accrues no active tool usage. A zero-speed spindle has zero torque/power in this simplified model. A zero target alone does not instantly stop a moving spindle. No stopping tolerance or intervention execution is introduced.

Status: F02-A mathematical modelling complete following finalization audit and 282 passing tests. F02-B dataset compatibility and shared ML contracts remain pending Haridhar's approval and joint agreement. F03 is ready upon Faiz's authorization and must remain independent of dataset-specific assumptions. No F03 implementation, ML, backend, storage, scheduling or fault engine.
