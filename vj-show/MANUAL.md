# Show manual

<!-- vj-show/manual.py writes this file. Change manual.py, not this file. -->

## Start

```sh
vj-show/show
```

You need: an Apple Silicon Mac, Magic and Homebrew. One command starts the show: `vj-show/show`. It installs the rest. It needs no option and nothing from an earlier run. Type each command in a terminal, in the mmv-skills folder.

1. **Connect and play music.** In Audio MIDI Setup, make a Multi-Output Device with your speakers and BlackHole 2ch. Select it as the sound output. Play music. If you have a MIDI Mix, connect it with its cable.
2. **Start the show.** Run `vj-show/show`. It installs what is missing, checks the Mac, builds the show, opens it in Magic, restarts the audio output of Magic and starts the director. The first run needs the network and takes some minutes. A `FAIL` line tells you the fix. The terminal needs the macOS Accessibility permission. `Magic hears level ...`: good. `Magic hears nothing`: restart the audio output. Stop the director with Control+C.
3. **Put the picture on the projector.** Use an extended desktop, not mirror. In Magic, push **Command+F** until the picture is on the projector. Do not close the Editor window: that stops Magic.

To end: pull the master fader down. Push Control+C. Stop Magic.

## Alternatives

Use an option only if you want the other behaviour.

| `vj-show/show` and | Adds |
| --- | --- |
| `--words fast` | Words come sooner, about 2 s after the voice and not 5 s. Fewer words show. |
| `--words light` | Words from one speech engine: little load for the Mac. Fewer words show. |
| `--library` | Keeps the songs that it hears, and knows the songs of `.venv/bin/python vj-show/director.py index <music folder>`: position, drops, stored words, emotion. |
| `--online` | Song names (Shazam) and lyrics from the network. It sends sound and heard lines. |
| `--midi-map vj-show/data/midimix.json` | The MIDI map that `.venv/bin/python vj-show/director.py learn` made. |
| `--size 1280x720` | Render size. Default: 1920x1080. |
| `--dry-run` | Installs, checks and builds, then says what it found. Magic is not opened. |

**Magic** draws the picture. The **director** listens to the music and decides what Magic shows. The **MIDI Mix** is your controller, if you have one.

All of it in pictures, with a cue card to print: [docs/vj-show/index.html](../docs/vj-show/index.html).

## What plays now

- **Chapter:** The SOLO light that is on.
- **Look:** The last change line, `decks (12, 3) A dissolve`: the letter is the old side, so 3 is the new look. With no `dissolve` or `wipe` at the end (hard cut), the number at the letter is the look.
- **Song:** The status line, each 5 seconds: `song <code>` for a known song (only with `--library`), else `song -`.
- **Song name:** Only with `--online`: `name: artist - title`, after a search.

```
  42.1s  124.0 BPM  drop      drop      chapter Blueprint  decks (12, 3) A dissolve
  45.0s  124.0 BPM beat    93.0 groove    level -18.2 dB  song -  cpu  9.1%  Magic fps 60.0
name: artist - title
```

## No movement

The picture does not move with the music:

1. Read the director status line. `silence` or a level below -55 dB: select the Multi-Output Device as the sound output of the Mac.
2. Else restart the audio output of Magic. In Magic: Open the menu **Window > Input Sources Window...**. Click **the drop-down button (top right)**. Click **Audio Output Device**. Click **Restart Output Device**.

If this does not help, run `.venv/bin/python vj-show/build.py --open`. The picture stops while the show loads.

Restart the audio output after each time that you open the show by hand.

## Controls (MIDI Mix)

|  | 1 | 2 | 3 | 4 | 5 | 6 | 7 | 8 | Right side |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| Top knob | **NEXT PAIR** | **TURN HUE** |  |  |  |  |  |  |  |
| MUTE button | **NEXT** | **HOLD** | **BLACK** | **SAFE** | **MANUAL** | **BEAT ONE** | **HALF** | **DOUBLE** | BANK left: **BACK** |
| SOLO button | light: Arrival | light: Blueprint | light: Descent | light: Organism | light: Horizon | light: Overload | light: Afterglow |  | BANK right: **FORWARD** |
| REC ARM button | **ARM CUT** | **MARK DROP** | **HIDE WORD** | **MORE WORDS** | **FEWER WORDS** | **EMOTION PAGE** | **AUTO** | **NO EMOTION** |  |
| Fader | **SETTING A** | **SETTING B** | **WORDS** | **BUILD** |  |  |  |  | Master fader: **BRIGHTNESS** |

Chapter lights (SOLO 1 to 7): The light that is on shows the chapter. A push does nothing while the emotion page is closed.

## Emotions

With `--library`, the show takes the emotion from the lyrics of a known song. To choose one: push **EMOTION PAGE**, then push a button of this table. Push it again to go back to automatic.

| Button | SOLO 1 | SOLO 2 | SOLO 3 | SOLO 4 | SOLO 5 | SOLO 6 | SOLO 7 | SOLO 8 | AUTO | NO EMOTION |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| Emotion | love | betrayal | longing | joy | euphoria | melancholy | anger | hope | calm | awe |

## Emergency

| Problem | Do this |
| --- | --- |
| The picture must go away now | Push **BLACK**. Or pull the **master fader** down. |
| The picture is too wild | Push **SAFE**. Goes to the calm look 0 (void_horizon) in 4 beats. If a change runs, it starts after that change. |
| This look must stay | Push **HOLD**. |
| The director stopped or does strange things | Push **Control+C** in its terminal. Pull the **master fader** down first if the picture must stay dark: BLACK ends and the brightness goes to 100 %. The look stays until you run `.venv/bin/python vj-show/director.py run`, which picks a new look. |

No director: only the master fader and BLACK operate. BLACK is black only while you hold it.
