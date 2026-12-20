# F03 implementation

Files: simulation/machines/machine.py owns lifecycle and snapshots; simulation/engine/clock.py owns elapsed simulation time; simulation/engine/manager.py coordinates registered machines; simulation/examples/run_simulation.py shows three independent instances. Tests are in tests/simulation/test_machine.py, test_clock.py and test_manager.py.

Machine public interface: start(), stop(), set_load(load), set_target_rpm(rpm), set_environment(environment), step(delta_time), get_state(), reset(). Constructor accepts identifier, F02 configuration, initial F02 state, environment, initial commands and positive stopping tolerance. get_state returns a frozen MachineSnapshot containing a frozen F02 state and latest StepResult. Requests are validated before mutation; start/stop require valid lifecycle transitions.

SimulationClock.advance(delta_time) and reset() validate finite non-negative seconds. SimulationManager.register(machine) rejects duplicate IDs; get_machine(id) retrieves a controllable instance; snapshots() returns immutable views; step(delta_time) previews every machine before committing any; reset() restores machines and time.

RUNNING permits load and speed changes. STOPPING rejects them, disables cutting and decays RPM. The endpoint tolerance snap sets RPM, torque, power and generated heat to zero when entering OFFLINE. Offline steps continue thermal evolution. Reset restores initial commands, environment, state, lifecycle and latest derived result.

Limitations: single-threaded manager, no real-time scheduler, no fault/maintenance lifecycle, no process-cycle dataset wear, no final contracts, no calibrated dynamics. The endpoint approximation can count a full startup step of cutting when the spindle began at rest. Snap-to-zero is a numerical approximation; no industrial stopping certification is implied.
