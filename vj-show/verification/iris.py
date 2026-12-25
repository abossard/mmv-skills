"""EA IRIS, the flash analyzer: build it, record frames to a video, analyze the video."""
import csv
import json
import shutil
import subprocess

import numpy as np

from . import WORK
from .measures import hold

IRIS = WORK / "b-iris" / "example" / "IrisApp"


def write_video(path, take_t, frames, fps=60):
    """Frames at their times -> constant rate mp4."""
    grid = np.arange(take_t[0], take_t[-1], 1 / fps)
    h, w = frames[0].shape[0] // 2 * 2, frames[0].shape[1] // 2 * 2
    ffmpeg = subprocess.Popen(["ffmpeg", "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{w}x{h}",
                               "-r", str(fps), "-i", "-", "-c:v", "libx264", "-crf", "12", "-pix_fmt", "yuv420p",
                               str(path)], stdin=subprocess.PIPE)
    for i in hold(take_t, np.arange(len(take_t)), grid):
        ffmpeg.stdin.write(np.ascontiguousarray(frames[i][:h, :w]).tobytes())
    ffmpeg.stdin.close()
    if ffmpeg.wait():
        raise RuntimeError("ffmpeg failed for %s" % path)


def flashes(folder, name, t, frames):
    """EA IRIS on a recording -> frames in failure (more than 3 flashes in a second), and in extended failure."""
    if not IRIS.exists():
        raise RuntimeError("IRIS is not built: python3 vj-show/verify.py --build-iris")
    write_video(folder / f"{name}.mp4", t, frames)
    shutil.copy(WORK / "iris-src" / "config" / "appsettings.json", folder)
    with open(folder / f"{name}.iris.log", "w") as log:
        subprocess.run([IRIS, "-v", f"{name}.mp4", "-j", "1", "-p", "0"], cwd=folder, stdout=log, stderr=log, check=True)
    result = json.loads((folder / "Results" / f"{name}.mp4" / "result.json").read_text())
    total = lambda key: sum(result[k][key] for k in ("TotalLuminanceIncidents", "TotalRedIncidents"))
    with open(folder / "Results" / f"{name}.mp4" / "framedata.csv") as f:
        most = max((int(r["LuminanceTransitions"]) for r in csv.DictReader(f)), default=0)
    return {"flash_fail_frames": total("FlashFailFrames"), "extended_fail_frames": total("ExtendedFailFrames"),
            "most_transitions_per_s": most}


def build_iris():
    """EA IRIS and the libraries it needs, all inside .work/verify. FFmpeg comes from Homebrew."""
    WORK.mkdir(parents=True, exist_ok=True)
    run = lambda *cmd: subprocess.run(["nice", *map(str, cmd)], cwd=WORK, check=True)
    for name, url, tag in (("iris-src", "electronicarts/IRIS", None), ("opencv-src", "opencv/opencv", "4.12.0"),
                           ("spdlog-src", "gabime/spdlog", "v1.15.3"), ("json-src", "nlohmann/json", "v3.12.0")):
        if not (WORK / name).exists():
            run("git", "clone", "-q", "--depth", "1", *(["--branch", tag] if tag else []),
                f"https://github.com/{url}.git", name)
    prefix = WORK / "prefix"
    off = "TESTS PERF_TESTS EXAMPLES opencv_apps JAVA opencv_python3".split()
    without = "FFMPEG GSTREAMER QT OPENJPEG JASPER OPENEXR TIFF WEBP AVIF PROTOBUF ITT LAPACK".split()
    for name, options in (
            ("json", ["-DJSON_BuildTests=OFF"]), ("spdlog", []),
            ("opencv", ["-DBUILD_LIST=core,imgproc,imgcodecs,videoio,highgui,features2d,flann",
                        *[f"-DBUILD_{k}=OFF" for k in off],
                        *[f"-DWITH_{k}=OFF" for k in without]])):
        run("cmake", "-S", f"{name}-src", "-B", f"b-{name}", "-G", "Ninja", "-DCMAKE_BUILD_TYPE=Release",
            f"-DCMAKE_INSTALL_PREFIX={prefix}", *options)
        run("cmake", "--build", f"b-{name}", "-j6")
        run("cmake", "--install", f"b-{name}")
    (WORK / "cmake").mkdir(exist_ok=True)
    (WORK / "cmake" / "FindFFMPEG.cmake").write_text(
        "find_package(PkgConfig REQUIRED)\npkg_check_modules(FF REQUIRED IMPORTED_TARGET libavformat libavcodec libavutil)\n"
        "set(FFMPEG_LIBRARIES PkgConfig::FF)\nset(FFMPEG_FOUND TRUE)\n")
    run("cmake", "-S", "iris-src", "-B", "b-iris", "-G", "Ninja", "-DCMAKE_BUILD_TYPE=Release",
        f"-DCMAKE_PREFIX_PATH={prefix}", f"-DCMAKE_MODULE_PATH={WORK / 'cmake'}", "-DBUILD_EXAMPLE_APP=ON",
        "-DEXPORT_IRIS=OFF", "-DEXPORT_UTILS=OFF")
    run("cmake", "--build", "b-iris", "-j6")
