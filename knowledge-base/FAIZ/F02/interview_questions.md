# F02 interview questions

1. Why distinguish state and commands?

   Requested speed can differ from actual speed during actuator response.

2. Why immutable configuration?

   It prevents accidental parameter changes during a calculation.

3. Is nominal RPM a maximum?

   No; it is a reference value. Approved operating limits are unresolved.

4. What does normalized load mean here?

   A dimensionless demand input in [0,1], not an inferred physical measurement.

5. Why baseline torque?

   It approximates running demand without cutting; stopped torque is zero in our model.

6. What is a response time constant?

   The time to achieve about 63.2% of a constant speed change.

7. Is this a motor model?

   Only first-order speed relaxation; inertia and electrical dynamics are omitted.

8. How is power derived?

   F01 multiplies torque by angular velocity converted from RPM.

9. Is heat fraction efficiency?

   No, it describes assumed heat entering our thermal node.

10. When does reducing load cool the machine?

   Only when resulting heat generation falls below heat removal.

11. What is equilibrium temperature?

   Ambient plus constant heat divided by positive conductance.

12. Why reject large time steps?

   Euler cooling may oscillate or diverge; our ratio limit is one.

13. How is usage accumulated?

   One minute per 60 active cutting seconds; no usage reversal.

14. What happens after requesting zero RPM?

   Speed decays asymptotically; no threshold or shutdown executor is implemented.

15. Why provisional telemetry?

   Dataset and feature semantics need approval from both engineers.

16. Who selects interventions?

   Haridhar's controller; Faiz's simulator will validate execution later.

17. How do we prevent label leakage?

   Keep hidden fault labels out of the model input feature set.

18. What does the test suite prove?

   Formula and validation consistency; it cannot establish real-machine fidelity.
