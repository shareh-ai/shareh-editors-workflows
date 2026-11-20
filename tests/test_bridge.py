"""The bridge is tested against a stand-in panel that speaks the same protocol as the real one."""

import asyncio
import json

import pytest
import websockets

from pipeline.bridge import Bridge, BridgeError, main, validate_timeline
from pipeline.job import create_job, read_json, write_json

HELLO = {"type": "hello", "premiere_version": "27.0", "panel_version": "0.1.0"}
TIMELINE = {
    "name": "Physics 07 first cut", "fps": 25.0, "duration_s": 600.0,
    "tracks": [
        {"id": "V1", "kind": "video", "clips": [
            {"name": "cam A.mp4", "start_s": 0.0, "end_s": 600.0, "source_path": "D:/footage/cam A.mp4",
             "source_in_s": 12.0, "source_out_s": 612.0}]},
        {"id": "A1", "kind": "audio", "clips": []},
    ],
}


async def fake_panel(port, answer, hello=HELLO, delay_s=0.0):
    """Connect like the real panel, say hello, answer one request with `answer(request)`."""
    async with websockets.connect(f"ws://127.0.0.1:{port}") as socket:
        await socket.send(json.dumps(hello))
        request = json.loads(await socket.recv())
        await asyncio.sleep(delay_s)
        reply = answer(request)
        for message in reply if isinstance(reply, list) else [reply]:
            await socket.send(json.dumps({"id": request["id"], **message}))
        await socket.wait_closed()


def ok(data):
    return lambda request: {"type": "result", "ok": True, "data": data}


async def run(answer, command="read_timeline", args=None, wait_s=2.0, timeout_s=2.0, start_panel=True, **panel):
    async with Bridge(port=0) as bridge:
        task = asyncio.create_task(fake_panel(bridge.port, answer, **panel)) if start_panel else None
        try:
            hello = await bridge.wait_for_panel(wait_s)
            return hello, await bridge.request(command, args or {}, timeout_s)
        finally:
            if task:
                task.cancel()


def test_request_returns_what_the_panel_answers():
    hello, data = asyncio.run(run(ok(TIMELINE)))
    assert data == TIMELINE
    assert hello["premiere_version"] == "27.0"


def test_command_and_args_reach_the_panel():
    seen = {}

    def answer(request):
        seen.update(request)
        return {"type": "result", "ok": True, "data": {}}

    asyncio.run(run(answer, command="apply", args={"steps": [{"n": 1}], "save_as": "D:/out مشروع.prproj"}))
    assert seen["type"] == "request" and seen["command"] == "apply"
    assert seen["args"] == {"steps": [{"n": 1}], "save_as": "D:/out مشروع.prproj"}


def test_no_panel_gives_a_plain_instruction():
    with pytest.raises(BridgeError, match="Premiere panel did not connect"):
        asyncio.run(run(ok({}), wait_s=0.2, start_panel=False))


def test_panel_error_is_passed_on():
    answer = lambda request: {"type": "result", "ok": False, "error": "no sequence is open"}
    with pytest.raises(BridgeError, match="no sequence is open"):
        asyncio.run(run(answer))


def test_slow_panel_times_out_with_the_command_named():
    with pytest.raises(BridgeError, match="read_timeline.*no answer"):
        asyncio.run(run(ok({}), timeout_s=0.2, delay_s=1.0))


def test_progress_messages_are_collected_and_do_not_end_the_request():
    progress = []

    async def scenario():
        async with Bridge(port=0, on_progress=progress.append) as bridge:
            answer = lambda request: [
                {"type": "progress", "n": 1, "ok": True, "note": ""},
                {"type": "progress", "n": 2, "ok": False, "note": "track locked"},
                {"type": "result", "ok": True, "data": {"done": 1}}]
            task = asyncio.create_task(fake_panel(bridge.port, answer))
            await bridge.wait_for_panel(2.0)
            try:
                return await bridge.request("apply", {}, 2.0)
            finally:
                task.cancel()

    assert asyncio.run(scenario()) == {"done": 1}
    assert [(p["n"], p["ok"]) for p in progress] == [(1, True), (2, False)]


def test_panel_that_disconnects_mid_request_is_reported():
    async def rude_panel(port):
        async with websockets.connect(f"ws://127.0.0.1:{port}") as socket:
            await socket.send(json.dumps(HELLO))
            await socket.recv()

    async def scenario():
        async with Bridge(port=0) as bridge:
            task = asyncio.create_task(rude_panel(bridge.port))
            await bridge.wait_for_panel(2.0)
            try:
                await bridge.request("apply", {}, 2.0)
            finally:
                task.cancel()

    with pytest.raises(BridgeError, match="panel disconnected"):
        asyncio.run(scenario())


def test_garbage_from_the_panel_is_reported_not_raised_as_a_crash():
    async def garbage_panel(port):
        async with websockets.connect(f"ws://127.0.0.1:{port}") as socket:
            await socket.send("not json")
            await socket.wait_closed()

    async def scenario():
        async with Bridge(port=0) as bridge:
            task = asyncio.create_task(garbage_panel(bridge.port))
            try:
                await bridge.wait_for_panel(0.5)
            finally:
                task.cancel()

    with pytest.raises(BridgeError):
        asyncio.run(scenario())


def test_valid_timeline_has_no_errors():
    assert validate_timeline(TIMELINE) == []


@pytest.mark.parametrize("bad", [None, [], {}, {**TIMELINE, "fps": 0}, {**TIMELINE, "duration_s": "600"},
                                 {**TIMELINE, "tracks": None}, {**TIMELINE, "tracks": [None]},
                                 {**TIMELINE, "tracks": [{"id": "V1", "kind": "film", "clips": []}]},
                                 {**TIMELINE, "tracks": [{"id": "V1", "kind": "video", "clips": [{"start_s": 5}]}]},
                                 {**TIMELINE, "tracks": [{"id": "V1", "kind": "video", "clips": [
                                     {"name": "x", "start_s": 9.0, "end_s": 3.0, "source_path": "a",
                                      "source_in_s": 0.0, "source_out_s": 1.0}]}]}])
def test_malformed_timeline_is_reported_not_raised(bad):
    errors = validate_timeline(bad)
    assert errors and all(isinstance(e, str) for e in errors)


def run_main_with_panel(argv, answer, port=47611):
    async def scenario():
        panel = asyncio.create_task(retrying_panel(port, answer))
        try:
            return await asyncio.to_thread(main, argv + ["--port", str(port), "--wait", "5"])
        finally:
            panel.cancel()

    async def retrying_panel(port, answer):
        while True:
            try:
                await fake_panel(port, answer)
                return
            except OSError:
                await asyncio.sleep(0.05)

    return asyncio.run(scenario())


def test_main_read_writes_the_timeline_into_the_job(tmp_path, capsys):
    job = create_job(tmp_path / "my jobs", "فيزياء 07")
    assert run_main_with_panel(["read", str(job.root)], ok(TIMELINE)) == 0
    assert read_json(job.timeline) == TIMELINE
    assert "Premiere 27.0" in capsys.readouterr().out


def test_main_read_refuses_a_broken_timeline(tmp_path, capsys):
    job = create_job(tmp_path, "v1")
    assert run_main_with_panel(["read", str(job.root)], ok({"name": "x"})) == 1
    assert not job.timeline.exists()
    assert "timeline" in capsys.readouterr().out


def test_main_apply_sends_the_steps_and_saves_each_result(tmp_path, capsys):
    job = create_job(tmp_path, "v1")
    write_json(job.root / "build.json", {"steps": [{"n": 1, "action": "remove_range"}], "manual": [], "removed_s": 0})
    seen = {}

    def answer(request):
        seen.update(request["args"])
        return {"type": "result", "ok": True,
                "data": {"saved_as": "D:/p/v1 - Claude.prproj", "steps": [{"n": 1, "ok": True, "note": ""}]}}

    assert run_main_with_panel(["apply", str(job.root)], answer) == 0
    assert seen["steps"] == [{"n": 1, "action": "remove_range"}]
    assert read_json(job.root / "build-result.json")["steps"] == [{"n": 1, "ok": True, "note": ""}]


def test_main_without_a_panel_explains_what_to_open(tmp_path, capsys):
    job = create_job(tmp_path, "v1")
    assert main(["read", str(job.root), "--port", "47612", "--wait", "0.2"]) == 1
    out = capsys.readouterr().out
    assert "Premiere panel did not connect" in out and "Traceback" not in out
