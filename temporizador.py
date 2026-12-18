"""Control the PopStatus LEDs from the U1's print status."""
import asyncio
import json
import time
from urllib.request import urlopen

from tornado.websocket import websocket_connect

from reconectar import route_address
from resolver import resolve

DELAY_SECONDS = 30 * 60
POLL_SECONDS = 10
MOONRAKER = "http://127.0.0.1:7125"
STATUS = "/printer/objects/query?print_stats&webhooks"


def moonraker(path):
    with urlopen(MOONRAKER + path, timeout=3) as response:
        return json.load(response)["result"]


def get_status():
    return moonraker(STATUS)["status"]


def desired_light(status, latest_job, now):
    printer = status["print_stats"]
    if printer["state"] in {"printing", "paused", "error"}:
        return True
    if status["webhooks"]["state"] != "ready":
        return None
    if printer["state"] not in {"standby", "complete"} or not latest_job:
        return None
    if latest_job["status"] != "completed":
        return None
    if printer["state"] == "complete" and printer["filename"] != latest_job["filename"]:
        return None
    elapsed = now - latest_job["end_time"]
    return elapsed < DELAY_SECONDS if elapsed >= 0 else None


def target_light():
    status = get_status()
    job = None
    if status["print_stats"]["state"] in {"standby", "complete"}:
        jobs = moonraker("/server/history/list?limit=1&order=desc")["jobs"]
        job = jobs[0] if jobs else None
    return desired_light(status, job, time.time())


async def read_light(ip, requested=None):
    async with asyncio.timeout(5):
        ws = await websocket_connect(f"ws://{ip}/ws", connect_timeout=3)
        try:
            state = json.loads(await ws.read_message())
            name = state.get("sta", {}).get("hostname", "")
            current = state.get("rgb_mode", {}).get("light_on_off")
            if name.casefold() != "popstatus" or type(current) is not bool:
                raise ValueError("O dispositivo não confirmou a identidade da PopStatus")
            if requested is not None and current != requested:
                if await asyncio.to_thread(target_light) != requested:
                    raise RuntimeError("O estado da impressão mudou durante a consulta")
                await ws.write_message(json.dumps({"rgb_switch": {"total_switch": int(requested)}}))
                await asyncio.sleep(0.3)
            return current
        finally:
            ws.close()


def log(message):
    with open("/run/popstatus-temporizador.log", "a") as stream:
        stream.write(message + "\n")


def run():
    previous = None
    previous_error = None
    ip = None
    while True:
        try:
            requested = target_light()
            if requested is None:
                previous = None
            elif requested != previous:
                if ip is None:
                    ip = resolve()
                route_address(ip)
                current = asyncio.run(read_light(ip, requested))
                if current != requested and asyncio.run(read_light(ip)) != requested:
                    raise RuntimeError("A PopStatus não confirmou o estado dos LEDs")
                previous = requested
                log("LEDs ligados" if requested else "LEDs apagados")
            previous_error = None
        except Exception as exc:
            ip = None
            error = str(exc) or type(exc).__name__
            if error != previous_error:
                log(f"PopStatus: {error}")
                previous_error = error
        time.sleep(POLL_SECONDS)


if __name__ == "__main__":
    run()
