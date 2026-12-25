#!/usr/bin/env bash
# setup.sh install | update | doctor | lyrics-db
set -uo pipefail

SHOW="$(cd "$(dirname "$0")" && pwd)"
VENV="$(dirname "$SHOW")/.venv"
PY="$VENV/bin/python"
INDEX="https://packagefeedproxy.microsoft.io/pypi/simple/"

install() {
  command -v uv >/dev/null || { echo "uv is missing: brew install uv"; return 1; }
  command -v ffmpeg >/dev/null || { echo "ffmpeg is missing: brew install ffmpeg"; return 1; }
  [ -x "$PY" ] || uv venv -p 3.12 "$VENV" || return 1
  uv pip install -p "$PY" --index-url "$INDEX" "$@" -r "$SHOW/requirements.txt" || return 1
  mkdir -p "$SHOW/data" && echo '*' > "$SHOW/data/.gitignore"
  "$PY" "$SHOW/vocals.py" --download && "$PY" "$SHOW/emotion.py" --download
}

FAILED=0
check() {   # name, fix hint, command...
  local name="$1" hint="$2" out
  shift 2
  if out="$("$@" 2>&1)"; then
    echo "PASS  $name"
  else
    echo "FAIL  $name"
    [ -n "$out" ] && echo "      ${out##*$'\n'}"
    echo "      fix: $hint"
    FAILED=1
  fi
}

py() { "$PY" -c "$1"; }

doctor() {
  local rerun="vj-show/setup.sh install"
  check "Python 3.12 environment" "$rerun" py 'import sys; assert sys.version_info[:2] == (3, 12), sys.version'
  check "Python packages" "$rerun" py 'import mido, rtmidi, sounddevice, numpy, scipy, PIL, mir_eval, moderngl, shazamio, onnxruntime, pywhispercpp, mlx_whisper, huggingface_hub, tokenizers'
  check "Models load and run" "$rerun (needs network once)" "$PY" "$SHOW/vocals.py" --check
  check "Emotion model loads and runs" "$rerun (needs network once)" py "
import sys; sys.path.insert(0, '$SHOW')
import emotion; emotion.text_model()(['hello'])"
  check "ffmpeg" "brew install ffmpeg" command -v ffmpeg
  check "BlackHole 2ch present" "brew install blackhole-2ch, then restart the Mac" py '
import sounddevice as sd
assert any(d["name"] == "BlackHole 2ch" and d["max_input_channels"] for d in sd.query_devices()), "device not found"'
  check "Microphone permission" "System Settings > Privacy & Security > Microphone: allow this terminal app" py '
import objc
av = {}
objc.loadBundle("AVFoundation", av, "/System/Library/Frameworks/AVFoundation.framework")
status = av["AVCaptureDevice"].authorizationStatusForMediaType_("soun")
assert status == 3, {0: "not asked yet", 1: "restricted", 2: "denied"}[status]'
  check "BlackHole has signal" "play music; send it to a Multi-Output Device that contains BlackHole 2ch" py '
import sounddevice as sd
x = sd.rec(96000, 48000, 2, device="BlackHole 2ch", blocking=True)
assert abs(x).max() > 0.001, "silence for 2 s"'
  check "MIDI Mix ports" "connect the AKAI MIDI Mix with USB" py '
import mido
assert "MIDI Mix" in mido.get_input_names() and "MIDI Mix" in mido.get_output_names(), mido.get_input_names()'
  check "Magic installed" "install Magic Music Visuals from magicmusicvisuals.com" test -d /Applications/Magic.app
  check "Syphon for Python" "$rerun" py 'import syphon'
  check "Disk space (10 GB free)" "free some space" py "
import shutil
free = shutil.disk_usage('$SHOW').free / 1e9
assert free > 10, f'{free:.0f} GB free'"
  return $FAILED
}

case "${1:-}" in
  install) install ;;
  update)  install --upgrade ;;
  lyrics-db)   # optional: offline lyric search, downloads about 17 GB once
    uv pip install -p "$PY" --index-url "$INDEX" pyarrow && "$PY" "$SHOW/vocals.py" --build-lyrics-db ;;
  doctor)  doctor ;;
  *) echo "usage: $0 install | update | doctor | lyrics-db"; exit 2 ;;
esac
