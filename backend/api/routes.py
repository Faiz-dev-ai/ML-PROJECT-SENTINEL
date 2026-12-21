from typing import Annotated
from fastapi import APIRouter, Depends
from backend.api.dependencies import service
from backend.api.realtime import Player
from backend.schemas import (
    Identifier, StepRequest, ControlsRequest, FaultRequest, MaintenanceRequest,
    SimulationView, MachineView, TelemetryView, HealthResponse,
)
from backend.services.simulation import SimulationService

Service = Annotated[SimulationService, Depends(service)]
router = APIRouter()


@router.get("/health", response_model=HealthResponse)
def health(app: Service):
    """Report readiness of the initialized local simulation."""
    app.read()
    return HealthResponse()


@router.get("/api/v1/simulation", response_model=SimulationView)
def simulation(app: Service):
    """Read the current clock and observable machine snapshots."""
    return app.read()


@router.post("/api/v1/simulation/step", response_model=SimulationView)
def step(request: StepRequest, player: Player):
    """Advance all machines atomically and sample telemetry when due."""
    return player.manual_step(request)


@router.post("/api/v1/simulation/reset", response_model=SimulationView)
def reset(player: Player):
    """Reset physics, clock and sensor streams. Injected fault schedules replay."""
    return player.reset()


@router.get("/api/v1/machines", response_model=list[MachineView])
def machines(app: Service):
    """List observable machine state."""
    return app.read().machines


@router.get("/api/v1/machines/{machine_id}", response_model=MachineView)
def machine(machine_id: Identifier, app: Service):
    """Read one machine, including current lifecycle and process counters."""
    return app.read(machine_id)


@router.post("/api/v1/machines/{machine_id}/start", response_model=MachineView)
def start(machine_id: Identifier, app: Service):
    """Request RUNNING from an eligible OFFLINE machine."""
    return app.execute("start", machine_id)


@router.post("/api/v1/machines/{machine_id}/stop", response_model=MachineView)
def stop(machine_id: Identifier, app: Service):
    """Disengage cutting and request spindle deceleration."""
    return app.execute("stop", machine_id)


@router.patch("/api/v1/machines/{machine_id}/controls", response_model=MachineView)
def controls(machine_id: Identifier, request: ControlsRequest, app: Service):
    """Apply load and/or RPM together. Example body is {"load": 0.6, "rpm": 1500}."""
    return app.execute("controls", machine_id, request)


@router.get("/api/v1/machines/{machine_id}/telemetry", response_model=TelemetryView)
def telemetry(machine_id: Identifier, app: Service):
    """Read the last cached sample. Its timestamp and eligibility describe sample time."""
    return app.read(machine_id, telemetry=True)


@router.post("/api/v1/machines/{machine_id}/faults", response_model=MachineView)
def faults(machine_id: Identifier, request: FaultRequest, app: Service):
    """Schedule a fault at absolute simulation seconds. IDs must be unique per machine."""
    return app.execute("faults", machine_id, request)


@router.post("/api/v1/machines/{machine_id}/maintenance", response_model=MachineView)
def maintenance(machine_id: Identifier, request: MaintenanceRequest, app: Service):
    """Begin timed maintenance while OFFLINE or FAILED with zero actual RPM."""
    return app.execute("maintenance", machine_id, request)
