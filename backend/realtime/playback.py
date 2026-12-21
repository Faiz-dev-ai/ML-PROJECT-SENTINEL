"""One lifespan-owned playback loop and at most one scheduled inference batch."""
import asyncio
import logging
from time import monotonic

from backend.schemas import StepRequest
from backend.services.simulation import ServiceError
from .history import HistoryError
from .models import PlaybackRequest, PlaybackStatus

_LOG = logging.getLogger(__name__)


class Playback:
    def __init__(self, simulation, intelligence, settings):
        self.simulation = simulation
        self.intelligence = intelligence
        self.settings = settings
        self._loop = asyncio.get_running_loop()
        self._wake = asyncio.Event()
        self._playing = False
        self._closing = False
        self._epoch = 0
        self._speed = 1.0
        self._step = min(settings.playback_step, settings.max_step_seconds)
        self._due = 0.0
        self._inference_enabled = settings.scheduled_inference
        self._inference_interval = settings.inference_interval
        self._inference_due = 0.0
        self._inference_generation = None
        self._seen = {}
        self._rotation = 0
        self._in_flight = False
        self._inference_status = "idle" if self._inference_enabled else "disabled"
        self._last_error = None
        self._inference_task = None
        self._task = self._loop.create_task(self._run(), name="sentinel-playback")

    def status(self):
        with self.simulation.integration_guard():
            return PlaybackStatus(
                playing=self._playing, speed=self._speed, step_seconds=self._step,
                simulation_time=self.simulation.read().simulation_time, generation=self.simulation.generation,
                inference_enabled=self._inference_enabled, inference_interval=self._inference_interval,
                inference_in_flight=self._in_flight, inference_status=self._inference_status,
                last_error=self._last_error,
            )

    def _invalidate(self):
        self._epoch += 1
        self._due = monotonic() + self._step / self._speed
        self._loop.call_soon_threadsafe(self._wake.set)

    def play(self):
        with self.simulation.integration_guard():
            if not self._playing:
                self._playing = True
                self._last_error = None
                self._invalidate()
            return self.status()

    def pause(self):
        with self.simulation.integration_guard():
            if self._playing:
                self._playing = False
                self._invalidate()
            return self.status()

    def configure(self, request: PlaybackRequest):
        with self.simulation.integration_guard():
            if request.step_seconds is not None and request.step_seconds > self.settings.max_step_seconds:
                raise ServiceError(422, "step_limit", "Playback step exceeds the configured maximum")
            self._speed = request.speed if request.speed is not None else self._speed
            self._step = request.step_seconds if request.step_seconds is not None else self._step
            if request.inference_interval is not None:
                self._inference_interval = request.inference_interval
            if request.inference_enabled is not None:
                self._inference_enabled = request.inference_enabled
            self._inference_status = "idle" if self._inference_enabled else "disabled"
            self._invalidate()
            return self.status()

    def manual_step(self, request: StepRequest):
        with self.simulation.integration_guard():
            if self._playing:
                raise ServiceError(409, "playback_active", "Pause playback before manually stepping")
            return self.simulation.execute("step", request=request)

    def reset(self):
        with self.simulation.integration_guard():
            result = self.simulation.execute("reset")
            self._playing = False
            self._last_error = None
            self._invalidate()
            return result

    def _plan(self):
        with self.simulation.integration_guard():
            if self._closing:
                return None, None, True
            return self._epoch, self._due if self._playing else None, False

    def _tick(self, epoch):
        with self.simulation.integration_guard():
            if self._closing or not self._playing or epoch != self._epoch:
                return None
            try:
                state = self.simulation.execute("step", request=StepRequest(seconds=self._step))
            except (HistoryError, ServiceError) as error:
                self._playing = False
                self._last_error = "history_unavailable" if isinstance(error, HistoryError) else error.code
                self._invalidate()
                return None
            except Exception:
                _LOG.exception("Playback step failed")
                self._playing = False
                self._last_error = "internal_error"
                self._invalidate()
                return None

            interval = self._step / self._speed
            current = monotonic()
            self._due += interval
            if self._due <= current:
                self._due = current + interval
            return self._schedule_inference(state, epoch)

    def _schedule_inference(self, state, epoch):
        if not self._inference_enabled:
            return None
        if self._inference_generation != self.simulation.generation:
            self._inference_generation = self.simulation.generation
            self._inference_due = 0.0
            self._seen.clear()
            self._rotation = 0
        if self.intelligence.status().availability == "unconfigured":
            self._inference_status = "unconfigured"
            return None
        if self._in_flight:
            self._inference_status = "waiting_for_service"
            return None
        if state.simulation_time + 1e-12 < self._inference_due:
            return None

        candidates = []
        machines = state.machines
        ordered = machines[self._rotation:] + machines[:self._rotation]
        for machine in ordered:
            identifier = machine.observation.machine_id
            try:
                sample = self.simulation.inference_snapshot(identifier)
            except ServiceError:
                continue
            if self._seen.get(identifier) != sample.sample_id:
                candidates.append(sample)
        if not candidates:
            self._inference_status = "waiting_for_eligible_sample"
            return None

        self._inference_due = state.simulation_time + self._inference_interval
        self._in_flight = True
        self._inference_status = "running"
        # If an intervention advances the shared revision, rotate priority next time.
        first_id = candidates[0].sample.payload.machine_id
        self._rotation = (next(i for i, machine in enumerate(machines)
                               if machine.observation.machine_id == first_id) + 1) % len(machines)
        return epoch, monotonic() + self.settings.inference_window, candidates

    def _infer(self, batch):
        epoch, deadline, candidates = batch

        def permit():
            return self._playing and not self._closing and self._epoch == epoch and monotonic() <= deadline

        status = "completed"
        try:
            for sample in candidates:
                identifier = sample.sample.payload.machine_id
                with self.simulation.integration_guard():
                    if not permit() or not self.simulation.is_current(sample):
                        status = "window_elapsed" if monotonic() > deadline else "invalidated"
                        break
                    self._seen[identifier] = sample.sample_id
                try:
                    result = self.intelligence.infer(identifier, expected=sample, permit=permit)
                    if result.disposition == "stale_response":
                        status = "window_elapsed" if monotonic() > deadline else "invalidated"
                        break
                except ServiceError as error:
                    status = error.code
                    break
        except HistoryError:
            status = "history_unavailable"
        except Exception:
            _LOG.exception("Scheduled inference failed")
            status = "internal_error"
        finally:
            with self.simulation.integration_guard():
                self._in_flight = False
                self._inference_status = status if self._inference_enabled else "disabled"

    async def _run(self):
        while True:
            self._wake.clear()
            epoch, due, closing = await asyncio.to_thread(self._plan)
            if closing:
                return
            if due is None:
                await self._wake.wait()
                continue
            try:
                await asyncio.wait_for(self._wake.wait(), timeout=max(0, due - monotonic()))
                continue
            except TimeoutError:
                pass
            batch = await asyncio.to_thread(self._tick, epoch)
            if batch is not None:
                self._inference_task = asyncio.create_task(asyncio.to_thread(self._infer, batch))
                await asyncio.wait({self._inference_task}, timeout=max(0, batch[1] - monotonic()))

    async def close(self):
        def request_close():
            with self.simulation.integration_guard():
                self._closing = True
                self._playing = False
                self._invalidate()

        await asyncio.to_thread(request_close)
        await self._task
        if self._inference_task is not None:
            await self._inference_task
