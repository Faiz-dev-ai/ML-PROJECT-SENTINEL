# Code explanation

- Machine.__init__ validates identifier, F02 objects, zero initial RPM, command range and positive tolerance; it stores initial conditions for reset.
- Machine.start and stop enforce OFFLINE→RUNNING→STOPPING. stop sets target RPM to zero and cutting is absent from subsequent OperatingInputs.
- Machine.set_load, set_target_rpm and set_environment validate inputs before changing requests; RUNNING zero target must use stop().
- Machine._preview calls F02 calculate_step without mutation and returns a frozen candidate. It applies the tolerance snap only when STOPPING reaches the configured RPM.
- Machine._commit persists a successful candidate; step combines preview and commit. get_state returns frozen value objects.
- SimulationClock._preview checks non-negative finite delta and resulting time, guarding overflow; advance commits only after validation.
- SimulationManager.step previews the clock and all registered machines before any commit. A physics error therefore leaves every state and simulation time unchanged.
- The demonstration calls actual engine methods and prints their computed snapshots. No data or model prediction is fabricated.
