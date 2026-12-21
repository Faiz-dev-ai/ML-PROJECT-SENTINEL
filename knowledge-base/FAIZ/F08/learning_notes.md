# F08 learning notes

- Wall time determines when a step is attempted. The simulation clock advances by the requested model step. A monotonic clock avoids discontinuities when the system clock changes.
- The latest state is enough for animation. Charts and audit trails need durable records and a cursor when frames are coalesced or a connection drops.
- A run identifies one server session. A generation identifies one continuous simulation timeline inside it. Store both so reset cannot make telemetry timestamps ambiguous.
- Files can outlive live state. Restoring machinery would also require versioned checkpoints for event position, machine state and random streams. F08 stores observations and audit events.
- Keep the existing freshness guard. A short inference window gives useful responses time to act, while one in-flight batch and a deadline keep slow results from taking over playback.
- A transaction keeps prediction, intervention and machine changes aligned. A rejected command can still have an auditable outcome. A failed history write leaves the candidate state unpublished.
