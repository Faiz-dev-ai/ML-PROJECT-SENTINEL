# Backend fundamentals

HTTP methods communicate intent. GET reads resources, POST triggers commands, and PATCH changes selected controls. A REST route identifies a resource while a JSON body carries validated inputs. Status codes let clients distinguish accepted commands from invalid requests or state conflicts.

FastAPI maps routes and Pydantic schemas into request validation, response serialization and OpenAPI documentation. Uvicorn runs the ASGI application and manages server startup and shutdown. Lifespan allocates each application's simulation state and closes it when the server stops.

Pydantic rejects unexpected request fields and non-finite measurements. Numerical strings and booleans are rejected by the shared numerical validator. Fault and maintenance kinds are restricted to the existing enums through literal schemas.

The application service coordinates commands independently of HTTP routing. A lock serializes concurrent state changes. Candidate-state copying gives multi-field controls and multi-machine stepping a common rollback boundary. Read requests acquire the same lock to see coherent state.

The backend uses the existing mathematical simulator and process observations. Operational data and cached classifier features retain distinct schemas. Cached eligibility describes the sampled moment and requires separate control-safety evaluation before future autonomous use.
