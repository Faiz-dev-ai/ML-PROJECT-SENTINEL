# Architecture

F03 adds a stateful Machine wrapper around F02's pure calculate_step, a simulation clock, and a manager. Each machine owns its own immutable mathematical state, immutable configuration, commands and environment. The manager previews all machine steps and clock advancement before committing any result. No physics equation is duplicated. The engine has no dataset, ML, service, storage, visualization, wall-clock or scheduling dependency. F02-B contracts remain provisional.

F02 is split into completed F02-A mathematical modelling and F02-B. F02-B's official AI4I dataset inspection is complete; its nested telemetry and intervention contracts remain provisional pending joint approval. F03 is authorized independently. Its generic simulation engine must not depend on AI4I fields, encodings, sampling rates, product-type wear increments or failure thresholds. Any future dataset adapter belongs at a separately approved boundary.

F02 adds frozen configuration, state, operating inputs and environment in simulation/models. A pure calculate_step returns updated state plus derived step quantities. Generic operating_load, rotational_dynamics and energy helpers reuse F01 math. No persistent loop is implemented. Provisional telemetry/intervention boundaries are Markdown drafts, not runtime APIs. See knowledge-base/FAIZ/F02 for integration order, numerical policies and limitations.

F01 consists of stateless standard-library functions in simulation/physics. Mechanics handles magnitudes; thermal handles a lumped energy balance; degradation accumulates usage. A small private validation module shares scalar checks. Pytest tests live in tests/simulation. Visualization has no dependency within the physics layer.

Future machine orchestration, telemetry, backend, storage, frontend and ML integration are not implemented. Faiz owns simulation/backend/frontend; Haridhar owns ML/control. Both must approve shared contracts.
