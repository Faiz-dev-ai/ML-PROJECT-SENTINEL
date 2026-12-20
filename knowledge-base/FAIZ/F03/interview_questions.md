# F03 interview questions and answers

1. Why have a Machine wrapper? It retains runtime state while the F02 math remains pure.
2. How is configuration different from state? Configuration holds coefficients; state holds changing RPM, temperature and usage.
3. Why separate commanded from actual RPM? The response law takes time to reach a request.
4. What are the lifecycle states? OFFLINE, RUNNING and STOPPING.
5. Why is STOPPING separate from OFFLINE? Speed and temperature continue evolving while the spindle slows.
6. Why use a stopping tolerance? First-order exponential decay approaches zero asymptotically.
7. Does stopping accrue tool usage? No; cutting is disengaged immediately.
8. What can happen while OFFLINE? Temperature can relax toward ambient.
9. What does zero elapsed time do? It preserves physical state and latest derived results.
10. How does the manager ensure atomic steps? It computes every candidate and next clock value before committing any.
11. Is simulation time wall-clock time? No; the clock only advances when instructed.
12. What does reset restore? Initial machine state, requests, environment, lifecycle and clock.
13. Is active usage the AI4I wear feature? No; process-cycle wear is a later, separate quantity.
14. Can the demo claim realistic CNC performance? No; its coefficients are illustrative and uncalibrated.
