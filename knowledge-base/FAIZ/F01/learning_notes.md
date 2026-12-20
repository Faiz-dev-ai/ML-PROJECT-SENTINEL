# F01 learning notes

## F01.1 — Industrial machines and CNC operation

CNC executes programmed tool motion to remove material. A drilling spindle rotates while feed advances the tool. One revolution at 1500 RPM takes 60/1500 = 0.04 s. SENTINEL initially models simplified machining physics, not CNC motion planning.

## F01.2 — Rotational speed and RPM

RPM counts revolutions per minute; angular velocity measures radians per second. omega = 2*pi*RPM/60. At 1500 RPM, omega = 157.07963 rad/s. Speed alone does not specify cutting demand.

## F01.3 — Torque

Torque is the turning effect of force. For perpendicular loading, tau = F*r. 100 N at 0.4 m yields 40 N m. Non-perpendicular forces would require sin(theta), outside this helper's assumption.

## F01.4 — Mechanical power

Power is energy transferred per second: P = tau*omega. 40 N m at 1500 RPM gives 6283.1853 W. This is shaft power, not electrical consumption or automatically heat generation.

## F01.5 — Operating load

Load describes demand relative to capability. An illustrative ratio is demanded torque/rated torque: 40/80 = 0.5. This is not our finalized load equation; speed, feed, material and tool condition also matter. Shared operating ranges await agreement.

## F01.6 — Heat generation and cooling

Thermal capacity stores energy per Kelvin; conductance transfers watts per Kelvin. Q_out = k*(T-Ta). k=10 W/K and a 10 K difference yields 100 W outward. Euler balance T_new=T+(Q_in-Q_out)*dt/C yields 310.5 K for 310 K, 800 W, 300 W, 10 s and 10000 J/K. For isolated linear cooling, explicit Euler stability requires 0<k*dt/C<2; monotonic relaxation requires at most 1. These bounds do not validate a complete coupled model.

## F01.7 — Tool wear and degradation

Physical wear is material loss or geometry change; accumulated usage is a proxy. U_new=U+rate*dt; 100+1.5*10=115 usage units. Lower future demand may slow accumulation, but cannot undo previous wear. Calibration to actual wear remains future work.

## F01.8 — Machine failure mechanisms

Overheating, fatigue, vibration and tool damage can cause faults. A hypothetical temperature margin T_limit-T is 20 K for 350 K minus 330 K; these are illustrative numbers, not thresholds. Fault injection will deliberately perturb future model inputs or states to evaluate detection.

## F01.9 — Sensors and telemetry

Sensors sample physical quantities; telemetry transports observations with context. Sampling at 10 Hz gives dt=1/10=0.1 s. Real sensors introduce noise, bias, missing data and delay. F01 functions return ideal scalar quantities; schemas and sensor models are deferred.

## F01.10 — Digital twins and discrete-time simulation

A digital twin connects a model with observations of a physical asset. A discrete simulation advances state using x_next=x+rate*dt; rate=2 units/s over 0.5 s adds 1 unit. F01 supplies pure functions only; synchronization, time stepping and machine state are future targets.
