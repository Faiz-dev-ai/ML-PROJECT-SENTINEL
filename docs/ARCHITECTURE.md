# Architecture

F02 is split into completed F02-A mathematical modelling and pending F02-B dataset compatibility/shared ML contracts. F03 must use the generic mathematical inputs and remain independent of dataset-specific fields, encodings and parameter assumptions. Dataset adapters belong to a separately approved boundary; provisional contracts are not requirements for the core engine.

F02 adds frozen configuration, state, operating inputs and environment in simulation/models. A pure calculate_step returns updated state plus derived step quantities. Generic operating_load, rotational_dynamics and energy helpers reuse F01 math. No persistent loop is implemented. Provisional telemetry/intervention boundaries are Markdown drafts, not runtime APIs. See knowledge-base/FAIZ/F02 for integration order, numerical policies and limitations.

F01 consists of stateless standard-library functions in simulation/physics. Mechanics handles magnitudes; thermal handles a lumped energy balance; degradation accumulates usage. A small private validation module shares scalar checks. Pytest tests live in tests/simulation. Visualization has no dependency within the physics layer.

Future machine orchestration, telemetry, backend, storage, frontend and ML integration are not implemented. Faiz owns simulation/backend/frontend; Haridhar owns ML/control. Both must approve shared contracts.
