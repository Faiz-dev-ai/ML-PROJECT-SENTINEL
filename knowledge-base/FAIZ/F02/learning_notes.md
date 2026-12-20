# F02 learning notes

## F02.1 — Machine state variables

MachineState stores actual RPM, process temperature in K and active usage in minutes. Commands and environment are separate immutable inputs. For example, requesting 1500 RPM from rest does not mean the state is already at 1500 RPM.

## F02.2 — Machine configuration

MachineConfiguration is frozen and requires all seven parameters explicitly. The demonstration tuple (15 N m,50 N m,1500 RPM,2 s,0.1,10000 J/K,25 W/K) is illustrative, not calibrated. Nominal RPM is a reference, not a speed limit. Zero cooling is permitted; capacity, response time and nominal RPM must be positive.

## F02.3 — Load and torque

Running torque = baseline + coefficient*load, with load in [0,1]. With 15 and 50 N m, loads .5/.9/.6 produce 40/60/45 N m. Zero-speed torque is zero in the coupled model. A spinning non-cutting spindle has baseline torque. This relationship cannot predict forces for different materials or tool geometries.

## F02.4 — Rotational speed modelling

RPM_next = RPM_current + (RPM_target-RPM_current)*(1-exp(-dt/tau)). Time and tau are seconds. After tau, 63.2% of the change occurs: rest to 1500 RPM with tau=2 s reaches about 948.18 RPM after 2 s. expm1 improves precision for small steps. Convex weighting avoids subtracting very different speeds. This is exact relaxation under constant commands, not motor torque/inertia dynamics. Shutdown approaches zero asymptotically; no stopping threshold is invented.

## F02.5 — Mechanical power and heat generation

F01 supplies P=torque*2*pi*RPM/60 in watts. Heat = fraction*P, with fraction in [0,1]. At 60 N m and 1500 RPM, P=9424.77796 W and heat=942.477796 W for fraction .1. This is effective heat into one node, not measured motor efficiency or a full conservation model of the spindle.

## F02.6 — Cooling and thermal equilibrium

Outward heat=k*(T-Ta). At 310 K, ambient 298 K and k=25 W/K, removal is 300 W. Euler update with C=10000 J/K and dt=10 s gives 310.642477796 K. Constant heat equilibrium is Ta+heat/k for k>0: about 335.6991 K. With zero conductance, this expression is undefined; positive heat accumulates without a cooling equilibrium.

## F02.7 — Tool usage and degradation

Active usage increment is dt/60 minutes. Ten active seconds add 0.1666667 minutes. Engagement, positive load and positive endpoint speed are all required. Reduced demand does not reverse accumulated usage. Actual wear, equivalent damage and replacement are not implemented.

## F02.8 — Numerical stability

For linear cooling Euler stability requires 0<k*dt/C<2; at most 1 gives monotonic relaxation. Our stricter policy rejects ratios above 1; zero time or zero conductance are valid. The example ratio is .025 and maximum supported cooling step is 400 s. This bound alone does not establish physical accuracy. No clamping hides unstable temperatures.

## F02.9 — Dataset compatibility

AI4I is only a candidate. If selected, use the candidate fields and units provided in the task, with an explicit adapter mapping internal tool_usage_minutes to provisional tool_wear. Dataset feature semantics, preprocessing and parameter ranges still require joint confirmation. Nominal settings are not dataset calibration.

## F02.10 — Shared telemetry and intervention contracts

Draft Markdown specifies boundaries only. Faiz produces validated simulation quantities; Haridhar owns ML assessment and controller decisions. Both approve feature and intervention semantics. Hidden fault labels remain evaluation-only. No serializers, command execution or final schemas are implemented.
