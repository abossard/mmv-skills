# Emotion language

A second register next to the sparse dark one in `DESIGN.md`. It fills the screen with colour. The limits "lit area under 40 %", "mostly black" and "two colours" do not apply here.

Data: `emotions.json`. Marks in this page: **[n]** = source n at the end, **[J]** = our own judgement (assumed, examine it again after a show).

![Each emotion on three looks, in three grounds](emotion-palettes.jpg)

## One sentence

```
EMOTION  on a  GROUND:  SHAPE  moves  MOTION  in  SPACE,  then  CHANGE,  says  WORDS
betrayal on a  night:   angle  moves  split   in  two halves, then wipe, says slices
```

One emotion at a time. Two emotions meet only in a change. [J]

## Map

Right = pleasant. Up = excited. The two axes are from [10]. The positions are [J].

```mermaid
quadrantChart
    x-axis Unpleasant --> Pleasant
    y-axis Quiet --> Excited
    love: [0.90, 0.55]
    betrayal: [0.15, 0.70]
    longing: [0.40, 0.35]
    joy: [0.93, 0.73]
    euphoria: [0.90, 0.97]
    melancholy: [0.20, 0.20]
    anger: [0.13, 0.93]
    hope: [0.80, 0.58]
    calm: [0.80, 0.13]
    awe: [0.68, 0.78]
```

## Ground

The ground is the background colour. It sets how near the feeling is. [J]

| Ground | Picture | Use |
|---|---|---|
| night | rich light on a very dark tint | inside, private, strong |
| colour | pastel light on a full, strong colour | massive, warm, open |
| paper | coloured ink on a pale tint | tender, memory, after |

Paper shows filled shapes well. Thin lines become weak on paper (seen in the picture above, `G_fluid_corona`).

## Words of the language

| Emotion | Colour | Shape, direction | Motion | Change | Words |
|---|---|---|---|---|---|
| love | rose, peach, pink, orchid | curve, inward | breathe, merge | dissolve 16 beats | fill, horizon |
| betrayal | acid green, teal, a rest of crimson | angle, apart | split, slip | wipe 2 beats | slices |
| longing | indigo, lilac, one far warm point | curve, away | reach, recede | dissolve 16 beats | horizon |
| joy | sun, orange, aqua, pink | curve, up | bounce, bloom | dissolve 4 beats | fill |
| euphoria | magenta, orange, cyan, violet | curve and ray, out | surge, flood | cut on the drop | fill, eclipse |
| melancholy | slate blue, grey, dusk violet | curve, down | sink, fade | dissolve 16 beats | horizon, print |
| anger | red, black, hot orange | angle, forward | strike, press | wipe 1 beat | eclipse |
| hope | dawn gold, coral, new green, sky | curve, up | rise, open | wipe 8 beats | horizon, fill |
| calm | teal, sea blue, mint, lavender | curve, level | float, ripple | dissolve 32 beats | print, horizon |
| awe | ultramarine, turquoise, warm ember | curve, up and away | swell, tower | dissolve 16 beats | eclipse |

## Why

| Choice | Reason |
|---|---|
| red and pink for love, red and black for anger | found in 30 nations [1] |
| betrayal: green and yellow next to what is left of love | envy and jealousy words go to yellow, green, purple or red, different in each culture [2]. The cold turn is [J] |
| joy warm and yellow | yellow with joy in most nations, not in Egypt [1] |
| pale = gentle, saturated = excited | brightness adds pleasure, saturation adds arousal [3] |
| curve = soft feelings, angle = betrayal and anger | people match curves with calm and relief, angles with excitement [4] |
| speed and path carry the feeling | they have the strongest effect in small abstract motion [5] |
| up = joy and hope, down = melancholy | positive words are faster high on a screen, negative words low [6] |
| awe: one huge form, tiny detail | awe starts with a sense of vastness [7] |
| one colour plan for each part of the song | colour scripts in film [8] |
| a full field of one colour | Turrell's fields of light [9]. Stage design that serves the music [11] |

Culture changes some meanings: white also means sadness in China, purple means sadness in Greece [1]. Thus white is only a spark here, not an emotion. [J]

## Safe

- The ground never changes on a hit. Only the light moves with the beat.
- Change from one ground to a different ground in 2 beats or more. [J]
- No strobe, no stripes. The colour sweep is less than one period over the screen.
- `S_Safety` stays last.

## Tools

`S_Grade` inputs. With the defaults, the picture is the same as before these inputs.

| Input | Default | Effect |
|---|---|---|
| `mainR G B`, `accentR G B` | chapter colours | first two light colours |
| `main2R G B`, `accent2R G B` | same as the first defaults | second colours |
| `Spread` | 0 | second colours come in by a slow sweep over the screen |
| `Shade` | 0 | second colours come into the dimmer light |
| `bgR G B` | 0 (black) | ground |
| `Pastel` | 0 | paler colours, lifted shadows, weaker vignette |

```sh
# one input
.venv/bin/python vj-show/tools/render.py sheet G_ribbon_silk --set bgR=0.9 --set Spread=1 -o sheet.png
# all emotions on your looks: makes the picture above
.venv/bin/python vj-show/tools/emotions.py G_fluid_corona G_ribbon_silk G_tunnel_cells
```

In code, `emotions.grade_values(palette)` gives the `S_Grade` inputs of one palette.

Not done yet: the director and Magic do not read `emotions.json`.

## Sources

We read the page of [1] (summary). For the others we read search summaries only.

1. Jonauskaite and others, 2020: [summary](https://bps.org.uk/node/1441), [paper](https://doi.org/10.1177/0956797620948810)
2. Hupka and others, 1997: [summary](https://psychologytoday.com/gb/blog/culture-conscious/202011/do-people-everywhere-feel-blue-and-turn-green-envy)
3. [Valdez and Mehrabian, 1994](https://pubmed.ncbi.nlm.nih.gov/7996122/), [Wilms and Oberfeld, 2018](https://www.staff.uni-mainz.de/oberfeld/downloads/Wilms-Oberfeld2018_Article_ColorAndEmotionEffectsOfHueSat.pdf)
4. [Blazhenkova and Kumar, angular and curved shapes](https://journals.sagepub.com/doi/abs/10.1177/0301006617731048)
5. [Motion and emotion in abstract shapes](https://summit.sfu.ca/_flysystem/fedora/sfu_migrate/9904/ETD4866.pdf)
6. [Meier and Robinson, 2004](https://www.psychologicalscience.org/journals/psychological-science/j.0956-7976.2004.00659.x/). Later tests of this effect are mixed.
7. [Awe, white paper](https://ggsc.berkeley.edu/images/uploads/GGSC-JTF%5FWhite%5FPaper-Awe%5FFINAL.pdf)
8. [Pixar colour scripts](https://www.moma.org/audio/playlist/192/2581), [Storaro, writing with light](https://nofilmschool.com/2013/05/vittorio-storaro-dps-write-with-light)
9. [Turrell, enlightened spaces](https://www.technologyreview.com/2014/04/19/112003/enlightened-spaces/)
10. [Russell, a circumplex model of affect, 1980](https://pdodds.w3.uvm.edu/research/papers/others/1980/russell1980a.pdf)
11. [Es Devlin, interview](https://www.cbc.ca/arts/q/our-job-is-to-envision-something-that-doesn-t-yet-exist-es-devlin-on-her-stage-designs-1.7143549)
