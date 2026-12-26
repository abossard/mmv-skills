#!/usr/bin/env bash
# setup.sh ensure | install | update | doctor | lyrics-db
# `vj-show/show` runs `ensure`: install what is missing, then doctor. uv takes the package index from its own
# settings (UV_INDEX_URL or uv.toml), else PyPI.
set -uo pipefail
export ORT_DISABLE_TELEMETRY=1      # onnxruntime sends usage data to Microsoft without it

SHOW="$(cd "$(dirname "$0")" && pwd)"
VENV="$(dirname "$SHOW")/.venv"
PY="$VENV/bin/python"
BLACKHOLE=/Library/Audio/Plug-Ins/HAL/BlackHole2ch.driver

need() {   # command or test that says it is there, brew name
  eval "$1" >/dev/null 2>&1 && return
  command -v brew >/dev/null || { echo "$2 is missing and Homebrew is not here: see brew.sh"; return 1; }
  brew install "$2"
}

install() {
  # uv does not read pip's settings: take over a package index that pip is set to use
  if [ -z "${UV_INDEX_URL:-}" ]; then
    index=$(pip3 config list 2>/dev/null | sed -n "s/^global\.index-url='\(.*\)'$/\1/p" | tail -1)
    [ -n "$index" ] && export UV_INDEX_URL="$index"
  fi
  need "command -v uv" uv && need "command -v ffmpeg" ffmpeg && need "[ -d $BLACKHOLE ]" blackhole-2ch || return 1
  [ -x "$PY" ] || uv venv -p 3.12 "$VENV" || return 1
  uv pip install -p "$PY" "$@" -r "$SHOW/requirements.txt" || return 1
  mkdir -p "$SHOW/data" && echo '*' > "$SHOW/data/.gitignore"
  "$PY" "$SHOW/vocals.py" --download && "$PY" "$SHOW/emotion.py" --download
}

py() { "$PY" -c "import sys; sys.path.insert(0, '$SHOW')
$1"; }

PACKAGES='import platform, mido, rtmidi, sounddevice, numpy, scipy, PIL, mir_eval, moderngl, shazamio, onnxruntime, huggingface_hub, tokenizers
if platform.machine() == "arm64": import mlx_whisper, parakeet_mlx, torch, transformers'
MODELS='import platform, emotion, engines
if platform.machine() == "arm64": [engines.model(name) for name in engines.REPOS]
assert emotion.MODEL.exists(), "emotion model missing"'

present() {
  command -v ffmpeg && [ -d "$BLACKHOLE" ] && [ -x "$PY" ] && py "$PACKAGES" && py "$MODELS"
}

FAILED=0
check() {   # FAIL or WARN, name, fix hint, command...; only FAIL stops the show
  local level="$1" name="$2" hint="$3" out
  shift 3
  if out="$("$@" 2>&1)"; then
    echo "PASS  $name"
  else
    echo "$level  $name"
    [ -n "$out" ] && echo "      ${out##*$'\n'}"
    echo "      fix: $hint"
    [ "$level" = FAIL ] && FAILED=1
  fi
}

doctor() {
  local rerun="vj-show/setup.sh install"
  check FAIL "Python 3.12 environment" "$rerun" py 'assert sys.version_info[:2] == (3, 12), sys.version'
  check FAIL "Python packages" "$rerun" py "$PACKAGES"
  check FAIL "Models load and run" "$rerun (needs network once)" "$PY" "$SHOW/vocals.py" --check
  check WARN "Apple speech engine (words)" "macOS 26 and the Swift compiler: xcode-select --install; without it the other engines prove the words" py '
import engines; engines.load("apple")'
  check WARN "Emotion model loads and runs" "$rerun (only for the emotions of a library)" py '
import emotion; emotion.text_model()(["hello"])'
  check FAIL "ffmpeg" "brew install ffmpeg" command -v ffmpeg
  check FAIL "BlackHole 2ch present" "brew install blackhole-2ch, then restart the Mac" py '
import director, sounddevice as sd
assert director.loopback(sd.query_devices()) == director.DEVICE, "device not found"'
  check FAIL "Magic installed" "install Magic Music Visuals from magicmusicvisuals.com" test -d /Applications/Magic.app
  check WARN "Microphone permission" "System Settings > Privacy & Security > Microphone: allow this terminal app" py '
import objc
av = {}
objc.loadBundle("AVFoundation", av, "/System/Library/Frameworks/AVFoundation.framework")
status = av["AVCaptureDevice"].authorizationStatusForMediaType_("soun")
assert status == 3, {0: "not asked yet", 1: "restricted", 2: "denied"}[status]'
  check WARN "BlackHole has signal" "play music; send it to a Multi-Output Device that contains BlackHole 2ch" py '
import sounddevice as sd
x = sd.rec(96000, 48000, 2, device="BlackHole 2ch", blocking=True)
assert abs(x).max() > 0.001, "silence for 2 s"'
  check WARN "MIDI Mix ports" "connect the AKAI MIDI Mix with USB; without it the show runs by itself" py '
import mido
assert all(any("MIDI Mix" in n for n in names) for names in (mido.get_input_names(), mido.get_output_names())), "not connected"'
  check WARN "Syphon for Python (words)" "$rerun" py 'import syphon'
  check WARN "Disk space (10 GB free)" "free some space" py '
import shutil
free = shutil.disk_usage(sys.path[0]).free / 1e9
assert free > 10, f"{free:.0f} GB free"'
  return $FAILED
}

case "${1:-}" in
  ensure)  { present >/dev/null 2>&1 || install; } && doctor ;;
  install) install ;;
  update)  install --upgrade ;;
  lyrics-db)   # optional: offline lyric search of the library, downloads about 17 GB once
    uv pip install -p "$PY" pyarrow && "$PY" "$SHOW/vocals.py" --build-lyrics-db ;;
  doctor)  doctor ;;
  *) echo "usage: $0 ensure | install | update | doctor | lyrics-db"; exit 2 ;;
esac
