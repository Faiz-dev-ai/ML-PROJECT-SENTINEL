# Interview questions

1. What does CNC control?

   Programmed tool motion and process commands; our F01 equations do not model those trajectories.

2. What is RPM?

   Revolutions per minute; multiply by 2*pi/60 to obtain rad/s.

3. What creates torque?

   Force acting at a lever arm; F01 assumes perpendicular application.

4. How is shaft power calculated?

   Torque times angular velocity, yielding watts.

5. What is operating load?

   Demand relative to capability, with the final SENTINEL definition pending joint modelling.

6. Why is reducing RPM alone insufficient?

   Torque, feed, material and cooling also affect demand and temperature; existing damage remains.

7. Why use Kelvin?

   It provides an absolute temperature scale and permits explicit rejection of values below absolute zero.

8. Can heat removal be negative?

   Yes: signed outward heat flow becomes negative when surroundings supply heat.

9. What is explicit Euler?

   A first-order update using the current rate over one time step; large steps may be unstable.

10. Is usage equal to measured wear?

   No. Usage is a monotonic proxy; physical wear needs a calibrated model or measurement.

11. What is fault injection?

   Controlled introduction of abnormal conditions for evaluation; it is deferred beyond F01.

12. What would telemetry contain?

   Timestamped observations and agreed units/context; no final schema exists yet.

13. What makes a digital twin different from a standalone simulation?

   Connection to observations of a real asset; F01 alone is only mathematical groundwork.

14. Why separate modules?

   Mechanics, heat and usage can be tested and reused independently of rendering and orchestration.

15. Why unit test?

   Known examples verify formulas; boundary and invalid-input tests verify the API's constraints.

16. How does ML-assisted maintenance differ?

   Conventional rules or schedules use predefined criteria; learned models can estimate patterns from data. Haridhar owns that future layer.

17. What are the current limitations?

   No machine state, calibrated coefficients, sensors, stochastic effects, failure thresholds or validated physical fidelity.
