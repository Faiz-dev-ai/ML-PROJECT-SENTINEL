"""Exercise an already-running local API and print actual HTTP responses."""
from argparse import ArgumentParser
import json
import httpx


def main():
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("--port", type=int, default=8765)
    port = parser.parse_args().port
    with httpx.Client(base_url=f"http://127.0.0.1:{port}", timeout=10, trust_env=False) as client:
        scheduler = "/api/v1/scheduler"
        generation = client.get(scheduler).raise_for_status().json()["generation"]

        def request(method, path, body=None, expected=200):
            response = client.request(method, path, json=body, headers={"X-Simulation-Generation": generation})
            print(method, path, response.status_code, json.dumps(response.json()))
            if response.status_code != expected:
                raise RuntimeError(f"Expected HTTP {expected} from {method} {path}")
            return response

        machine = "/api/v1/machines/machine_001"
        simulation = "/api/v1/simulation"
        request("GET", "/health")
        request("GET", "/api/v1/machines")
        request("POST", machine + "/start")
        request("PATCH", machine + "/controls", {"load": .6})
        request("POST", simulation + "/step", {"seconds": 2})
        request("GET", machine + "/telemetry")
        request("POST", machine + "/faults", {
            "fault_id": "demo_overload", "kind": "OVERLOAD",
            "severity": .5, "injection_time": 2,
        })
        request("POST", machine + "/start", expected=409)
        request("PATCH", machine + "/controls", {"load": 2}, expected=422)
        request("POST", machine + "/stop")
        request("POST", simulation + "/step", {"seconds": 20})
        request("POST", machine + "/maintenance", {"kind": "REPAIR_MECHANICAL", "duration_seconds": 2})
        request("POST", simulation + "/step", {"seconds": 2})
        request("POST", simulation + "/reset")


if __name__ == "__main__":
    main()
