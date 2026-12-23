"""Run a loopback HTTP/WebSocket demo against a temporary SQLite file."""
from contextlib import contextmanager
import json
from pathlib import Path
import socket
from tempfile import TemporaryDirectory
from threading import Thread
from time import monotonic, sleep

import httpx
import uvicorn
from websockets.sync.client import connect

from backend.config import Settings
from backend.main import create_app


@contextmanager
def serve(settings):
    with socket.socket() as listener:
        listener.bind(("127.0.0.1", 0))
        listener.listen()
        port = listener.getsockname()[1]
        app = create_app(settings)
        server = uvicorn.Server(uvicorn.Config(app, log_level="warning", lifespan="on", ws="websockets"))
        worker = Thread(target=server.run, kwargs={"sockets": [listener]}, daemon=True)
        worker.start()
        try:
            deadline = monotonic() + 5
            while not server.started:
                if not worker.is_alive() or monotonic() >= deadline:
                    raise RuntimeError("Local demonstration server did not start")
                sleep(.01)
            yield app, port
        finally:
            server.should_exit = True
            worker.join(timeout=5)
            if worker.is_alive() or app.state.simulation is not None:
                raise RuntimeError("Local demonstration server did not shut down cleanly")


def main():
    with TemporaryDirectory(prefix="sentinel-f08-") as directory:
        settings = Settings(history_database=str(Path(directory, "history.sqlite3")), machine_count=1,
                            sample_interval=.25, playback_step=.25)
        machine = "/api/v1/machines/machine_001"
        scheduler = "/api/v1/scheduler"
        with serve(settings) as (_, port), httpx.Client(
            base_url=f"http://127.0.0.1:{port}", trust_env=False, timeout=4
        ) as client, connect(f"ws://127.0.0.1:{port}/api/v1/stream", proxy=None) as stream:
            initial = json.loads(stream.recv(timeout=4))
            assert initial["type"] == "snapshot"
            generation = initial["state"]["generation"]
            client.headers["X-Simulation-Generation"] = generation
            print(f"Initial WebSocket frame {initial['sequence']} at {initial['state']['simulation_time']:.2f} s")

            def next_at_least(timestamp):
                while True:
                    message = json.loads(stream.recv(timeout=4))
                    if message["state"]["simulation_time"] >= timestamp:
                        row = message["state"]["machines"][0]
                        print(f"Frame {message['sequence']} at {message['state']['simulation_time']:.2f} s "
                              f"with {row['actual_rpm']:.2f} RPM and {row['torque_nm']:.2f} Nm")
                        return message

            client.post(machine + "/start").raise_for_status()
            client.patch(scheduler, json={"speed": 8}).raise_for_status()
            client.post(scheduler + "/play").raise_for_status()
            next_at_least(1)
            paused = client.post(scheduler + "/pause").raise_for_status().json()["simulation_time"]
            sleep(.12)
            assert client.get(scheduler).raise_for_status().json()["simulation_time"] == paused
            print(f"Paused at {paused:.2f} s; clock held while paused")
            client.post(scheduler + "/resume").raise_for_status()
            next_at_least(paused + .5)
            client.post("/api/v1/simulation/reset").raise_for_status()
            assert client.get(scheduler).raise_for_status().json()["generation"] != generation
        print("First server shut down cleanly")

        with serve(settings) as (_, port), httpx.Client(
            base_url=f"http://127.0.0.1:{port}", trust_env=False, timeout=4
        ) as client:
            history = client.get("/api/v1/history/telemetry", params={"generation": generation}).raise_for_status().json()
            runs = client.get("/api/v1/history/runs").raise_for_status().json()["items"]
            assert len(history["items"]) > 1 and len(runs) == 2 and runs[0]["ended_at"]
            assert client.get(scheduler).raise_for_status().json()["simulation_time"] == 0
            end = history["items"][-1]["simulation_time"]
            print(f"Restart reopened {len(history['items'])} telemetry records up to {end:.2f} s "
                  f"from the first generation; live clock is 0.00 s")
        print("Second server shut down cleanly")


if __name__ == "__main__":
    main()
