# Architecture

F01 consists of stateless standard-library functions in simulation/physics. Mechanics handles magnitudes; thermal handles a lumped energy balance; degradation accumulates usage. A small private validation module shares scalar checks. Pytest tests live in tests/simulation. Visualization has no dependency within the physics layer.

Future machine orchestration, telemetry, backend, storage, frontend and ML integration are not implemented. Faiz owns simulation/backend/frontend; Haridhar owns ML/control. Both must approve shared contracts.
