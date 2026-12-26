"""Playback, historical queries and the versioned dashboard stream."""
import asyncio
from typing import Annotated

from fastapi import APIRouter, Depends, Request, Query, WebSocket, WebSocketDisconnect

from backend.api.dependencies import Generation
from backend.schemas import Identifier
from backend.services.simulation import ServiceError
from backend.realtime.history import HistoryError
from backend.realtime.models import (
    HEARTBEAT_SUBPROTOCOL, GenerationPage, HistoryPage, HistoryQuery, LiveMachine, LiveState, PageQuery,
    PlaybackRequest, PlaybackStatus, RecordKind, RunPage, StreamHeartbeat, StreamMessage,
)
from backend.realtime.playback import Playback

router = APIRouter(prefix="/api/v1", tags=["realtime"])

HEARTBEAT_SECONDS = 2.0
STREAM_POLL_SECONDS = .05
STREAM_SEND_TIMEOUT_SECONDS = 2.0


def playback(request: Request) -> Playback:
    instance = getattr(request.app.state, "playback", None)
    if instance is None:
        raise ServiceError(503, "unavailable", "Application lifespan is not active")
    return instance


Player = Annotated[Playback, Depends(playback)]


@router.get("/scheduler", response_model=PlaybackStatus)
def scheduler(player: Player):
    return player.status()


@router.post("/scheduler/play", response_model=PlaybackStatus)
def play(player: Player, generation: Generation):
    with player.simulation.integration_guard(generation):
        return player.play()


@router.post("/scheduler/pause", response_model=PlaybackStatus)
def pause(player: Player, generation: Generation):
    with player.simulation.integration_guard(generation):
        return player.pause()


@router.post("/scheduler/resume", response_model=PlaybackStatus)
def resume(player: Player, generation: Generation):
    with player.simulation.integration_guard(generation):
        return player.play()


@router.patch("/scheduler", response_model=PlaybackStatus)
def configure(body: PlaybackRequest, player: Player, generation: Generation):
    with player.simulation.integration_guard(generation):
        return player.configure(body)


def _page(rows, limit):
    items = rows[:limit]
    return {"items": items, "next_after": items[-1]["id"] if len(rows) > limit else None}


@router.get("/history/runs", response_model=RunPage)
def runs(query: Annotated[PageQuery, Query()], player: Player):
    return _page(player.simulation.history.runs(query.after, query.limit + 1), query.limit)


@router.get("/history/runs/{run_id}/generations", response_model=GenerationPage)
def generations(run_id: Identifier, query: Annotated[PageQuery, Query()], player: Player):
    return _page(player.simulation.history.generations(run_id, query.after, query.limit + 1), query.limit)


@router.get("/history/{kind}", response_model=HistoryPage)
def history(kind: RecordKind, query: Annotated[HistoryQuery, Query()], player: Player):
    # The public limit is at most 200. Read one extra row to detect continuation.
    expanded = query.model_copy(update={"limit": query.limit + 1})
    return _page(player.simulation.history.records(expanded, kind), query.limit)


def _collect(player: Playback, after: int | None):
    simulation = player.simulation
    with simulation.integration_guard():
        current = simulation.read()
        machines = []
        for view in current.machines:
            machine = view.observation
            fault, maintenance = simulation.observable_flags(machine.machine_id)
            machines.append(LiveMachine(
                machine_id=machine.machine_id, lifecycle=machine.lifecycle,
                actual_rpm=machine.state.actual_rpm, commanded_rpm=machine.commanded_rpm,
                operating_load=machine.requested_load, torque_nm=machine.latest.torque if machine.latest else None,
                mechanical_power_w=machine.latest.mechanical_power if machine.latest else None,
                process_temperature_k=machine.state.process_temperature,
                ambient_temperature_k=machine.environment.ambient_temperature,
                tool_wear_minutes=view.dataset_wear_minutes,
                active_cutting_minutes=machine.state.tool_usage_minutes,
                completed_cycles=view.completed_cycles,
                # A committed step result describes this machine's current simulation endpoint.
                physics_sample_time_seconds=view.simulation_time if machine.latest is not None else None,
                fault_active=fault, maintenance_active=maintenance,
                latest_prediction=player.intelligence.latest(machine.machine_id),
            ))
        storage = simulation.history
        cursor = storage.cursor()
        records = storage.records(HistoryQuery(after=after, limit=101)) if after is not None else []
        gap = len(records) > 100
        state = LiveState(
            run_id=storage.run_id, generation=simulation.generation, simulation_time=current.simulation_time,
            scheduler=player.status(), intelligence=player.intelligence.status(), machines=machines,
        )
        return state, cursor, [] if gap else records, gap


async def _wait_for_disconnect(socket):
    while True:
        incoming = await socket.receive()
        if incoming["type"] == "websocket.disconnect":
            return
        # The stream is read-only. Clients use REST for commands.


@router.websocket("/stream")
async def stream(socket: WebSocket):
    origin = socket.headers.get("origin")
    player = getattr(socket.app.state, "playback", None)
    if player is None:
        await socket.close(code=1013)
        return
    if origin is not None and origin not in player.settings.cors_origins:
        await socket.close(code=1008)
        return

    heartbeat_enabled = HEARTBEAT_SUBPROTOCOL in socket.scope.get("subprotocols", ())
    await socket.accept(subprotocol=HEARTBEAT_SUBPROTOCOL if heartbeat_enabled else None)
    reader = asyncio.create_task(_wait_for_disconnect(socket), name="sentinel-stream-reader")
    clock = asyncio.get_running_loop().time
    sequence, cursor, previous = 0, None, None
    last_sent = clock()
    try:
        while not reader.done():
            state, head, records, gap = await asyncio.to_thread(_collect, player, cursor)
            if reader.done():
                break
            if state != previous or head != cursor:
                sequence += 1
                message = StreamMessage(
                    type="snapshot" if cursor is None else "resync" if gap else "update",
                    sequence=sequence, history_cursor=head, state=state, records=records,
                )
                await asyncio.wait_for(socket.send_text(message.model_dump_json()), timeout=STREAM_SEND_TIMEOUT_SECONDS)
                previous, cursor = state, head
                last_sent = clock()
            elif heartbeat_enabled and clock() - last_sent >= HEARTBEAT_SECONDS:
                heartbeat = StreamHeartbeat(sequence=sequence)
                await asyncio.wait_for(socket.send_text(heartbeat.model_dump_json()), timeout=STREAM_SEND_TIMEOUT_SECONDS)
                last_sent = clock()
            await asyncio.wait({reader}, timeout=STREAM_POLL_SECONDS)
    except WebSocketDisconnect:
        pass
    except (TimeoutError, HistoryError, ServiceError):
        try:
            await asyncio.wait_for(socket.close(code=1013), timeout=.5)
        except (TimeoutError, WebSocketDisconnect, RuntimeError):
            pass
    finally:
        reader.cancel()
        await asyncio.gather(reader, return_exceptions=True)
