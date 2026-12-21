# F07 interview questions

1. **What distinguishes prediction and intervention?** Prediction reports the service's model output. Its controller requests an action, and the backend decides whether it can execute that request.
2. **Why must the upstream echo correlation?** The backend binds the result to one request, machine, sample, generation and state revision.
3. **Why release the simulation lock during HTTP?** A slow upstream should not block stepping, manual controls or reset.
4. **What happens if reset restores the same timestamp?** Reset assigns a new generation. Old responses cannot authorize actions even if their machine and timestamp match.
5. **Does eligibility authorize control?** Eligibility permits an inference call. Prediction validity, freshness, mode, compatibility and command constraints govern execution separately.
6. **How does the backend handle a score of 0.82?** It records the score with model version and provenance. The value has no verified real-world probability interpretation without calibration evidence.
7. **Why keep command IDs outside the rolling history?** Eviction must not allow an already processed ID to trigger an action again within the same machine and generation.
8. **How does rollback work?** F06 applies commands on a candidate copy and commits only after validation. Rejected or failed changes leave the active state intact.
9. **Why are maintenance and resume manual here?** They need stopped or recovered machine states. The inference cycle requires a current running and cutting observation.
10. **What proves the loop works without a live model?** The labeled HTTPX fixture exercises the real API and adapter, and a subsequent simulator step verifies the measured torque change.
