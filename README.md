# Circuit Builder

Say what a small circuit should do. A small AI model on your laptop draws it, a computer search finds part values you can buy and mends the wiring, two independent simulators must agree that it works, and it becomes a finished board layout.

Everything here is simulated. No circuit was built or measured in hardware.

## Results

18 sealed requests, each tried 3 times with the settings fixed beforehand. A design counts only if it hits the target in both simulators and at least 95 of 100 copies with ordinary, inexact parts still work.

| Method | Requests met | Lowest and highest run |
|---|---|---|
| The AI alone, one answer | 4% | 0% to 6% |
| Search without AI: copy the most similar practice circuit, then tune and mend it | 28% | one run |
| **AI and search together (full loop)** | **41%** | 39% to 44% |

- **The AI alone almost never works.** The gain of the full loop over it is 37 points (95% range 20 to 56).
- **Where the AI earns its place:** on 9 requests of a new kind, search without AI met none, the full loop 37%. On 9 requests of a kind seen in practice the search without AI did better, 56% against 44%.
- Over all 18 requests, the lead over the search without AI is 13 points, with a 95% range from 4 worse to 31 better. That is not proof.
- **Telling the AI what went wrong did not help.** The same number of fresh answers without that feedback met 48%. The settings were already fixed, so 41% stays the result.
- Seven of the 18 requests were never met. The app shows them too.

### These scores were corrected after the test

The first scoring, on 29 December 2026, said **52%** for the full loop and 39% for the search without AI. A review the same day found that the grader had passed circuits that do not do what was asked:

- an op-amp in requests that have no power supply for it,
- a "switch that ignores jitter" that switched the wrong way round, or that only worked at one speed,
- an LED driver that pushed 24 mA or more into a pin made for 0.5 mA,
- filters that were right at the measured points and let the unwanted signals back in elsewhere.

So every sentence of every request was compared with its checks, the missing ones were added, and the same saved designs were graded again. Nothing was designed again and no setting was changed. Two things to know when reading the scores: the correction was made with the sealed designs in view, and the search and the feedback had worked with the old, looser checks, so they never heard about the added ones. The first scores are kept in `results/first-score-sealed-qwen3.5-4b.json`, every design that lost its pass is in `results/regraded/changed.json`, and all of them are now part of the grader's own test.

The requests and their reference solutions were written for this project, by the same author as the search.

## Run it

You need Python 3.11 or newer. Nothing is installed or downloaded.

```
python start.py
```

It opens at http://127.0.0.1:8043 with ready designs, their boards and all 18 test requests.

To design for any number you type, with [Docker](https://www.docker.com/products/docker-desktop) and [Ollama](https://ollama.com) installed and a graphics card with 6 GB:

```
python start.py --full
```

The first time this fetches the simulators (0.5 GB), KiCad (0.8 GB) and the AI model (3.4 GB). A design then takes from under a minute to several minutes, and some fail.

## Check the result again (from the full project, not the zip)

```
docker build -t circuit-builder-sim -f docker/sim.dockerfile docker
python -m cb.regrade
python -m cb.score sealed qwen3.5-4b
```

This grades every saved design again and prints the table. To repeat the designing too:

```
git checkout first-scoring
python -m cb.repeat sealed qwen3.5-4b
```

`first-scoring` is the state before the correction, which the stored AI answers belong to. This takes the stored AI answers of the first run, does everything after them again from nothing, and compares every verdict. `python -m unittest discover tests` runs the tests. `python -m cb.textbook` compares both simulators with textbook formulas.

## Limits

- Small analog circuits up to 9 V: at most 10 parts, only resistors, capacitors, diodes, transistors and one kind of op-amp.
- The op-amp is a simple model with the main numbers of one datasheet. No noise, no temperature.
- Boards: two layers, up to about 20 parts, one connector, no mounting holes. KiCad finds no rule errors, which does not mean an engineer has reviewed them.

In the full project, `EXPLAIN.md` tells how it works, `SKILLS.md` what each part achieved, and `PLAN.md` the decisions and earlier work by others. Licences: [CREDITS.md](CREDITS.md).
