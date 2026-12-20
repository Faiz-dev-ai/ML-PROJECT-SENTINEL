# Code explanation

- rpm_to_angular_velocity(rpm) returns rad/s using 2*pi/60. RPM must be finite and non-negative; zero returns zero.
- calculate_torque(force, lever_arm) multiplies newtons by metres to return N m. Both magnitudes must be finite and non-negative. Force is perpendicular.
- calculate_mechanical_power(torque, rpm) reuses the speed converter and multiplies by N m to return watts. Both inputs must be non-negative; either zero gives zero.
- calculate_heat_transfer(cooling_coefficient, process_temperature, ambient_temperature) multiplies W/K by a Kelvin difference. Inputs are non-negative and finite, but the output may be negative because ambient heat may enter the system. Equal temperatures or zero conductance give zero.
- update_temperature(temperature, heat_generated, heat_removed, thermal_capacity, delta_time) returns Kelvin. Generated/removal rates are watts, capacity J/K and time seconds. Capacity must exceed zero. Time and generation cannot be negative; removal may be signed. All inputs are checked even for a zero step, which returns the original temperature. The net rate divided by capacity is K/s. Multiplying by seconds gives the Euler temperature increment. A negative or non-finite computed temperature raises ValueError rather than being clamped.
- accumulate_usage(current_usage, accumulation_rate, delta_time) returns usage units. Rate has usage units per chosen time unit; elapsed time must match. Each input is finite and non-negative, so accumulation cannot decrease usage.
- nonnegative and finite are private validation helpers. Wrong scalar types, including booleans, raise TypeError; non-finite or out-of-domain values raise ValueError. Computed results are checked for overflow to infinity as well.

No function stores state. The caller supplies all parameters and retains returned values. Extremely large integers and floating-point intermediate overflow are outside realistic machine ranges; no arbitrary-precision guarantee is provided.
