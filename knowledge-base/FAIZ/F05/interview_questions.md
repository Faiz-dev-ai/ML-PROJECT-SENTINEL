# F05 project interview questions and answers

1. **Why does telemetry read `get_process_observation()`?** It exposes the mathematical observation and F04 process counters without giving the adapter fault ground truth.
2. **Why not use `tool_usage_minutes` as tool wear?** It is elapsed active cutting time; AI4I-style wear advances 2/3/5 minutes per completed L/M/H process.
3. **What does Pydantic protect?** It rejects missing, extra, wrongly typed, negative and non-finite fields before serialization.
4. **Why is `schema_version` metadata?** A classifier should see the six feature values, while integration code can check contract compatibility.
5. **Why are noise streams separated?** A sample from another machine or sensor must not change one sensor's replay sequence.
6. **Why is tool wear not noised?** It is a discrete simulated process counter, not a continuous virtual sensor reading in this implementation.
7. **What happens if Gaussian noise makes torque negative?** The sample is rejected; neither RNG state nor the sampling schedule advances.
8. **What happens when a step crosses five sample intervals?** One current endpoint sample is emitted when queried; historical endpoints are never fabricated.
9. **Can an out-of-range active sample be eligible?** Yes, with a compatibility warning; the policy does not silently alter or drop a physically valid reading.
10. **Does a feature vector within all AI4I min/max bounds prove model compatibility?** No. Those are marginal bounds; correlations, time behavior and real-machine calibration remain untested.
