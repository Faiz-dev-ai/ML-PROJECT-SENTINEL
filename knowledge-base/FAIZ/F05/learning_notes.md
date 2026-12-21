# F05 fundamentals

- A sensor reading is an observation of state, not the internal state itself. F04 ground truth includes fault IDs, severity, conditions and maintenance records; the F05 feature vector contains only six observable measurements.
- Pydantic validates a fixed, versioned nested JSON schema. JSON numbers remain numbers, and metadata never enters the feature object.
- Kelvin is absolute temperature, RPM is shaft speed, Nm is torque, and dataset tool wear is minutes per completed process. Active cutting minutes measure elapsed operation and are not interchangeable with process wear.
- Noise standard deviation uses the same unit as its sensor. Independent seeded streams make results reproducible and prevent another machine or field from consuming its draws.
- Sampling frequency is a simulation-time schedule, not a wall-clock loop. One hertz is an engineering choice because AI4I has no timestamp column.
- Inference eligibility is a policy attached to a sample, not a feature. It avoids classifying stopped and idle states using an active-machining dataset; physical safety logic continues independently.
- A valid observation beyond the dataset's observed marginal ranges gets a warning. In-range marginals do not prove joint distribution compatibility.
