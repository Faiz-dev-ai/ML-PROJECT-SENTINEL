# F04 interview questions

1. What is the difference between a fault and a failure? A fault changes parameters; a failure is an assessed event that stops production.
2. Why modify cooling conductance instead of temperature? The thermal equation then produces the temperature change from heat balance.
3. How does mechanical overload affect F02? It raises the load-torque coefficient, which raises torque, power and heat.
4. What does rotational degradation change? The effective target RPM and the speed response time constant.
5. Is tool degradation the same as active minutes? No; it is a separate damage proxy.
6. When does AI4I-compatible wear increase? Only when an active process cycle completes.
7. What happens to an unfinished cycle on stop? Partial progress is discarded and no wear increment is credited.
8. Why are HDF and physical overheating separate? HDF is a synthetic low temperature-difference and low-RPM rule; physical overheating is an independent configurable high-temperature condition.
9. Why is PWF not applied offline? Zero power is normal when the machine is not machining.
10. What are OSF units? Wear minutes multiplied by torque Nm, giving min·Nm.
11. How is TWF reproducible? A seeded threshold and seeded replacement/failure draw.
12. Why is RNF per cycle? The documented probability applies to an eligible process, not every simulated second.
13. Can multiple AI4I conditions hold at once? Yes; deterministic HDF, PWF and OSF are independently assessed.
14. How does maintenance preserve history? It resets only targeted faults or current tool wear, never accumulated active cutting time or cycle count.
15. How is multi-machine random rollback achieved? Every machine and its RNG are previewed in a deep copy before any manager commit.
16. Why must hidden fault state stay out of ML inputs? Passing ground truth would leak labels and invalidate predictive evaluation.
