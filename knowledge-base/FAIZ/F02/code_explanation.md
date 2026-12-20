# Source guide

- configuration.py: MachineConfiguration validates all fields through F01 nonnegative, then requires positive nominal RPM, response time and capacity and heat fraction <=1. frozen=True prevents ordinary mutation.
- state.py: MachineState validates non-negative finite RPM, Kelvin and usage minutes. OperatingInputs validates commanded RPM, normalized load and strict boolean engagement. Environment validates Kelvin.
- operating_load.py: calculate_running_torque validates both N m coefficients and normalized demand; returns baseline + coefficient*load. The caller decides whether the spindle is running.
- rotational_dynamics.py: update_rotational_speed validates four non-negative finite inputs and positive tau. Weight=-expm1(-dt/tau); weighted current/target speeds return RPM, with no overshoot under ordinary finite inputs.
- energy.py: calculate_heat_generation checks non-negative shaft watts and fraction [0,1], returning their product in watts.
- coupled_physics.py: calculate_step checks object types and elapsed seconds; rejects k*dt/C>1. It then calls each physics helper in documented order. Active cutting is engagement AND load>0 AND endpoint RPM>0. Usage calls accumulate_usage with rate 1/60 minute/second. StepResult stores updated state and torque/power/generated/removed heat without hidden mutable state.

Important source expressions:

```python
ratio = (c.cooling_conductance / c.thermal_capacity) * delta_time
active = inputs.cutting and inputs.load > 0 and rpm > 0
usage = accumulate_usage(state.tool_usage_minutes, 1 / 60 if active else 0, delta_time)
```

No automatic clamping, randomization or side effects occur. Validation rejects NaN, infinity, negative magnitudes, booleans as numeric inputs and unsupported scalar types. As with F01, extreme arithmetic outside representable floating-point ranges may raise errors; arbitrary precision is not promised.
