# F06 interview questions

1. **Why use an application factory?** Each call creates an independent lifespan and simulation service, so tests and servers do not share mutable globals.
2. **What does Uvicorn do?** It serves the FastAPI ASGI application and invokes lifespan startup and shutdown.
3. **Why is telemetry GET cached?** Repeated monitoring requests should leave simulation time, sensor streams and cadence unchanged.
4. **When are new sensor samples consumed?** Initialization, reset and explicit steps sample when F05 says a sample is due.
5. **How are controls atomic?** Load and RPM changes are applied to a candidate copy and committed together after validation.
6. **How are concurrent commands coordinated?** A service lock serializes mutations and coherent reads in the single server process.
7. **What happens with multiple workers?** Each process owns its own simulation, so the local lock cannot synchronize them.
8. **Why can cached eligibility be stale?** The machine may receive a command or take a short step after the last sensor sample.
9. **How are faults reset?** F04 replays the stored injection schedule while the service resets telemetry streams and cache.
10. **What remains for F07?** Prediction validity, compatibility warnings and control safety need explicit evaluation before autonomous intervention.
