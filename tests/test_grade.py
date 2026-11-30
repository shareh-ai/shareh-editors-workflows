"""The house look as a LUT: stats of a frame, the transform that brings a flat camera to the house, the .cube."""

import subprocess

import numpy as np

from pipeline import grade


def flat_frame(seed=0):
    """A washed-out picture: grey-blue walls, a pale yellow shirt, little contrast."""
    rng = np.random.default_rng(seed)
    img = np.empty((90, 160, 3), np.float32)
    img[:] = (0.42, 0.48, 0.52)
    img[30:80, 60:100] = (0.62, 0.6, 0.42)
    img[10:25, 10:40] = (0.7, 0.7, 0.7)
    img += rng.normal(0, 0.03, img.shape).astype(np.float32)
    return np.clip(img, 0, 1)


def rich_frame(seed=1):
    rng = np.random.default_rng(seed)
    img = np.empty((90, 160, 3), np.float32)
    img[:] = (0.05, 0.32, 0.62)
    img[30:80, 60:100] = (0.95, 0.82, 0.1)
    img[10:25, 10:40] = (0.95, 0.95, 0.95)
    img[80:] = (0.02, 0.05, 0.12)
    img += rng.normal(0, 0.03, img.shape).astype(np.float32)
    return np.clip(img, 0, 1)


def test_lab_round_trip_keeps_the_colour():
    rgb = np.random.default_rng(3).random((500, 3))
    assert np.abs(grade.lab_to_rgb(grade.rgb_to_lab(rgb)) - rgb).max() < 1e-3


def test_a_flat_camera_is_brought_to_the_house_contrast_and_colour_without_moving_its_white_balance():
    house = grade.median_stats([grade.frame_stats(rich_frame(s)) for s in range(3)])
    frames = [flat_frame(s) for s in range(3)]
    params, before, after = grade.solve(frames, house)
    assert before["C"] < house["C"] * 0.6 and before["Lstd"] < house["Lstd"] * 0.8
    assert after["Lstd"] > before["Lstd"] * 1.2                    # more contrast
    assert after["C"] > before["C"] * 1.5                          # richer colour
    assert abs(after["wb_b"] - before["wb_b"]) < 2.0               # the light's colour is left alone
    assert abs(after["L"] - house["L"]) <= grade.BAND["L"] + 1.5   # exposure inside the band


def test_a_camera_already_in_the_house_look_is_left_almost_alone():
    house = grade.median_stats([grade.frame_stats(rich_frame(s)) for s in range(3)])
    params, before, after = grade.solve([rich_frame(7)], house)
    assert abs(params["g"] - 1) < 0.1 and abs(params["k"] - 1) < 0.15 and abs(params["s"] - 1) < 0.15


def test_the_cube_is_what_ffmpeg_and_premiere_read(tmp_path):
    p = dict(grade.IDENTITY, s=1.5, k=1.2)
    cube = grade.write_cube(tmp_path / "look.cube", p, size=9)
    lines = cube.read_text().splitlines()
    assert "LUT_3D_SIZE 9" in lines[:4] and len(lines) == 4 + 9 ** 3
    first, last = (np.array(lines[i].split(), float) for i in (4, -1))
    assert np.allclose(first, 0, atol=0.01) and np.allclose(last, 1, atol=0.01)   # black and white stay put
    red = np.array(lines[4 + 8].split(), float)                    # red changes fastest: (1, 0, 0)
    assert red[0] > 0.9 and red[1] < 0.1 and red[2] < 0.1
    src = tmp_path / "in.png"
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", "color=c=0x8899AA:s=32x32", "-frames:v", "1",
                    str(src)], check=True)
    done = subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", str(src), "-vf", f"lut3d=file={cube.name}",
                           "-frames:v", "1", "out.png"], cwd=tmp_path, capture_output=True, text=True)
    assert done.returncode == 0, done.stderr


def test_frames_most_like_the_camera_are_kept_for_the_house_look():
    camera = [rich_frame(s) for s in range(2)]
    board = np.full((90, 160, 3), (0.12, 0.13, 0.12), np.float32)
    board[20:40, 20:140] = (0.85, 0.63, 0.35)                      # a dark slate with gold writing
    kept = grade.like([board, rich_frame(5), board.copy(), rich_frame(6), board.copy()], camera, keep=0.4)
    assert len(kept) == 2 and all(k.mean(axis=(0, 1))[2] > 0.3 for k in kept)


def test_differences_name_what_is_off():
    house = {"L": 40, "Lstd": 18, "C": 27, "wb_a": 0, "wb_b": -5}
    assert grade.differences(dict(house), house) == []
    off = grade.differences({"L": 55, "Lstd": 10, "C": 27, "wb_a": 0, "wb_b": -5}, house)
    assert off[0].startswith("exposure +15") and any(o.startswith("contrast x0.56") for o in off)
