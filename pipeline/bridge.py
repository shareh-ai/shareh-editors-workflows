"""The bridge to Premiere.

Premiere cannot be started or scripted from outside. Instead, a panel installed in
Premiere connects to a small server on this machine. Each command here starts that
server, waits for the panel, sends one request and saves the answer in the job folder.

Messages are JSON:
  panel -> bridge   {"type": "hello", "premiere_version": "...", "panel_version": "..."}
  bridge -> panel   {"type": "request", "id": "...", "command": "...", "args": {...}}
  panel -> bridge   {"type": "progress", "id": "...", ...}            any number of times
  panel -> bridge   {"type": "result", "id": "...", "ok": true, "data": {...}}
                    {"type": "result", "id": "...", "ok": false, "error": "..."}
"""

import argparse
import asyncio
import json
import math
import sys
import uuid
from pathlib import Path

import websockets

from pipeline.job import open_job, read_json, utf8_stdout, write_json

DEFAULT_PORT = 47600
OPEN_PANEL = ("open Premiere, open the project and its sequence, then open the panel "
              "(Window > UXP Plugins > Editing Pipeline)")


class BridgeError(Exception):
    """Something went wrong between the pipeline and Premiere, said in one plain sentence."""


class Bridge:
    def __init__(self, port: int = DEFAULT_PORT, on_progress=None):
        self.port = port
        self._on_progress = on_progress
        self._server = None
        self._socket = None
        self._hello: asyncio.Future | None = None
        self._inbox: asyncio.Queue = asyncio.Queue()

    async def __aenter__(self) -> "Bridge":
        self._hello = asyncio.get_running_loop().create_future()
        try:
            self._server = await websockets.serve(self._handle, "127.0.0.1", self.port, max_size=None)
        except OSError:
            raise BridgeError(f"port {self.port} is in use: another job may be running") from None
        self.port = self._server.sockets[0].getsockname()[1]
        return self

    async def __aexit__(self, *exc) -> None:
        self._server.close()
        await self._server.wait_closed()

    async def _handle(self, socket) -> None:
        if self._socket is not None:
            await socket.close()
            return
        try:
            hello = json.loads(await socket.recv())
            if not isinstance(hello, dict) or hello.get("type") != "hello":
                raise ValueError
        except (ValueError, websockets.ConnectionClosed):
            if not self._hello.done():
                self._hello.set_exception(BridgeError("the Premiere panel sent something unreadable; reload the panel"))
            return
        self._socket = socket
        if not self._hello.done():
            self._hello.set_result(hello)
        try:
            async for raw in socket:
                try:
                    message = json.loads(raw)
                except ValueError:
                    continue
                if isinstance(message, dict):
                    await self._inbox.put(message)
        except websockets.ConnectionClosed:
            pass
        finally:
            await self._inbox.put(None)

    async def wait_for_panel(self, wait_s: float) -> dict:
        try:
            return await asyncio.wait_for(asyncio.shield(self._hello), wait_s)
        except asyncio.TimeoutError:
            raise BridgeError(f"Premiere panel did not connect within {wait_s:g}s: {OPEN_PANEL}") from None

    async def request(self, command: str, args: dict, timeout_s: float) -> dict:
        request_id = uuid.uuid4().hex
        await self._socket.send(json.dumps({"type": "request", "id": request_id, "command": command, "args": args},
                                           ensure_ascii=False))
        deadline = asyncio.get_running_loop().time() + timeout_s
        while True:
            remaining = deadline - asyncio.get_running_loop().time()
            try:
                message = await asyncio.wait_for(self._inbox.get(), max(remaining, 0.001))
            except asyncio.TimeoutError:
                raise BridgeError(f"{command}: no answer from the Premiere panel within {timeout_s:g}s") from None
            if message is None:
                raise BridgeError(f"{command}: the Premiere panel disconnected before answering")
            if message.get("id") != request_id:
                continue
            if message.get("type") == "progress":
                if self._on_progress:
                    self._on_progress(message)
            elif message.get("type") == "result":
                if message.get("ok"):
                    return message.get("data") or {}
                raise BridgeError(f"{command}: {message.get('error') or 'Premiere reported a failure'}")


def _is_number(value: object) -> bool:
    return isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value)


def validate_timeline(timeline: object) -> list[str]:
    """Check what the panel read from Premiere. Returns readable problems; never raises."""
    if not isinstance(timeline, dict):
        return ["timeline: must be an object"]
    errors = []
    if not isinstance(timeline.get("name"), str):
        errors.append("timeline: name is missing")
    if not _is_number(timeline.get("fps")) or timeline["fps"] <= 0:
        errors.append("timeline: fps must be a positive number")
    if not _is_number(timeline.get("duration_s")) or timeline["duration_s"] < 0:
        errors.append("timeline: duration_s must be a number of seconds")
    tracks = timeline.get("tracks")
    if not isinstance(tracks, list):
        return errors + ["timeline: tracks must be a list"]
    for position, track in enumerate(tracks, start=1):
        if not isinstance(track, dict) or not isinstance(track.get("id"), str):
            errors.append(f"timeline track #{position}: must be an object with an id")
            continue
        name = f"timeline track {track['id']}"
        if track.get("kind") not in ("video", "audio"):
            errors.append(f"{name}: kind must be video or audio")
        clips = track.get("clips")
        if not isinstance(clips, list):
            errors.append(f"{name}: clips must be a list")
            continue
        for index, clip in enumerate(clips, start=1):
            where = f"{name} clip #{index}"
            if not isinstance(clip, dict):
                errors.append(f"{where}: must be an object")
                continue
            for field in ("start_s", "end_s", "source_in_s", "source_out_s"):
                if not _is_number(clip.get(field)):
                    errors.append(f"{where}: {field} must be a number of seconds")
            for field in ("name", "source_path"):
                if not isinstance(clip.get(field), str):
                    errors.append(f"{where}: {field} must be text")
            if _is_number(clip.get("start_s")) and _is_number(clip.get("end_s")) and clip["end_s"] < clip["start_s"]:
                errors.append(f"{where}: ends before it starts")
    return errors


async def _one_request(command: str, args: dict, port: int, wait_s: float, timeout_s: float) -> tuple[dict, dict]:
    def show(message: dict) -> None:
        mark = "ok  " if message.get("ok") else "FAIL"
        print(f"  {mark} step {message.get('n')} {message.get('note') or ''}".rstrip(), flush=True)

    async with Bridge(port, on_progress=show) as bridge:
        print(f"waiting for the Premiere panel on port {bridge.port}...", flush=True)
        hello = await bridge.wait_for_panel(wait_s)
        print(f"connected to Premiere {hello.get('premiere_version', '?')}, "
              f"panel {hello.get('panel_version', '?')}", flush=True)
        return hello, await bridge.request(command, args, timeout_s)


def main(argv: list[str]) -> int:
    utf8_stdout()
    parser = argparse.ArgumentParser(prog="python -m pipeline.bridge")
    parser.add_argument("command", choices=["read", "apply", "selftest", "preview"])
    parser.add_argument("job_root", type=Path)
    parser.add_argument("--port", type=int, default=DEFAULT_PORT)
    parser.add_argument("--wait", type=float, default=120.0, help="seconds to wait for the panel to connect")
    parser.add_argument("--timeout", type=float, default=1800.0, help="seconds to wait for Premiere to finish")
    args = parser.parse_args(argv)

    try:
        job = open_job(args.job_root)
        if args.command == "read":
            request, payload = "read_timeline", {}
        elif args.command == "apply":
            build = read_json(job.root / "build.json")
            request, payload = "apply", {"steps": build["steps"], "save_as_suffix": " - Claude"}
        elif args.command == "selftest":
            request, payload = "self_test", {}
        else:
            request, payload = "export_preview", {"output": str(job.root / "preview.mp4")}
        _hello, data = asyncio.run(_one_request(request, payload, args.port, args.wait, args.timeout))
    except BridgeError as error:
        print(error)
        return 1
    except (FileNotFoundError, ValueError, KeyError, TypeError) as error:
        print(f"cannot run {args.command}: {error}")
        return 1

    if args.command == "read":
        errors = validate_timeline(data)
        if errors:
            print("the timeline Premiere sent is not usable:\n" + "\n".join(errors))
            return 1
        write_json(job.timeline, data)
        clips = sum(len(track["clips"]) for track in data["tracks"])
        print(f"timeline saved: {len(data['tracks'])} tracks, {clips} clips, {data['duration_s']:.1f}s")
    elif args.command == "apply":
        write_json(job.root / "build-result.json", data)
        steps = data.get("steps", []) if isinstance(data.get("steps"), list) else []
        failed = [s for s in steps if isinstance(s, dict) and not s.get("ok")]
        print(f"{len(steps) - len(failed)} of {len(steps)} actions applied; saved as {data.get('saved_as', '?')}")
    elif args.command == "selftest":
        write_json(job.root / "selftest.json", data)
        print(f"self-test results saved to {job.root / 'selftest.json'}")
    else:
        print(f"preview exported to {data.get('output', job.root / 'preview.mp4')}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
