"""A stand-in for the Premiere panel, speaking the same protocol.

Used by the tests, and runnable by hand to try the pipeline on a machine without Premiere:

    python tests/standin_panel.py [--port 47600] [--fail-step N]

It answers every request as if Premiere had done the work. It edits nothing.
"""

import argparse
import asyncio
import json

import websockets

HELLO = {"type": "hello", "premiere_version": "stand-in", "panel_version": "stand-in"}

SAMPLE_TIMELINE = {
    "name": "Sample first cut", "fps": 25.0, "duration_s": 600.0,
    "tracks": [
        {"id": "V1", "kind": "video", "clips": [
            {"name": "cam A.mp4", "start_s": 0.0, "end_s": 600.0, "source_path": "D:/footage/cam A.mp4",
             "source_in_s": 12.0, "source_out_s": 612.0}]},
        {"id": "V2", "kind": "video", "clips": [
            {"name": "cam B.mp4", "start_s": 120.0, "end_s": 180.0, "source_path": "D:/footage/cam B.mp4",
             "source_in_s": 132.0, "source_out_s": 192.0}]},
        {"id": "A1", "kind": "audio", "clips": [
            {"name": "cam A.mp4", "start_s": 0.0, "end_s": 600.0, "source_path": "D:/footage/cam A.mp4",
             "source_in_s": 12.0, "source_out_s": 612.0}]},
    ],
}


def answer(request: dict, timeline: dict, fail_steps: set[int]) -> list[dict]:
    command, args = request.get("command"), request.get("args") or {}
    if command == "read_timeline":
        return [{"type": "result", "ok": True, "data": timeline}]
    if command == "apply":
        results = [{"n": step["n"], "ok": step["n"] not in fail_steps,
                    "note": "stand-in refused this step" if step["n"] in fail_steps else ""}
                   for step in args.get("steps", [])]
        progress = [{"type": "progress", **result} for result in results]
        return progress + [{"type": "result", "ok": True,
                            "data": {"saved_as": f"Sample first cut{args.get('save_as_suffix', '')}.prproj",
                                     "steps": results}}]
    if command == "self_test":
        return [{"type": "result", "ok": True, "data": {"capabilities": [], "note": "stand-in panel: nothing tested"}}]
    if command == "export_preview":
        return [{"type": "result", "ok": False, "error": "the stand-in panel cannot export a preview"}]
    return [{"type": "result", "ok": False, "error": f"unknown command {command}"}]


async def serve_one_request(port: int, timeline: dict = SAMPLE_TIMELINE, fail_steps: set[int] = frozenset()) -> None:
    """Connect (retrying until the bridge is up), answer one request, and wait to be dismissed."""
    while True:
        try:
            socket = await websockets.connect(f"ws://127.0.0.1:{port}", max_size=None)
            break
        except OSError:
            await asyncio.sleep(0.05)
    async with socket:
        await socket.send(json.dumps(HELLO))
        request = json.loads(await socket.recv())
        for message in answer(request, timeline, set(fail_steps)):
            await socket.send(json.dumps({"id": request["id"], **message}, ensure_ascii=False))
        await socket.wait_closed()


async def serve_forever(port: int, fail_steps: set[int]) -> None:
    print(f"stand-in panel: answering on port {port}. Ctrl+C to stop.")
    while True:
        await serve_one_request(port, fail_steps=fail_steps)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--port", type=int, default=47600)
    parser.add_argument("--fail-step", type=int, action="append", default=[])
    options = parser.parse_args()
    try:
        asyncio.run(serve_forever(options.port, set(options.fail_step)))
    except KeyboardInterrupt:
        pass
