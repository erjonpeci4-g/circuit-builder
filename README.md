# Circuit Builder

Say what a small circuit should do. A small AI model on your laptop draws it, a computer search finds part values you can buy and mends the wiring, two independent simulators must agree that it works, and it becomes a finished board layout.

Everything here is simulated. No circuit was built or measured in hardware.

## Results

18 sealed requests, each tried 3 times, scored once with the settings fixed beforehand. A design counts only if it hits the target in both simulators and at least 95 of 100 copies with ordinary, inexact parts still work.

| Method | Requests met | Lowest and highest run |
|---|---|---|
| The AI alone, one answer | 4% | 0% to 6% |
| Search without AI: copy the most similar practice circuit, then tune and mend it | 39% | one run |
| **AI and search together (full loop)** | **52%** | 44% to 56% |

- **The AI alone almost never works.** The gain of the full loop over it is 48 points (95% range 28 to 69).
- **Where the AI earns its place:** on 9 requests of a new kind, search without AI met 1 (11%), the full loop 48%. On 9 requests of a kind seen in practice the search without AI did better, 67% against 56%.
- Over all 18 requests, the lead over the search without AI is 13 points, with a 95% range from 7 worse to 33 better. That is not proof.
- **Telling the AI what went wrong did not help.** The same number of fresh answers without that feedback met 63%. The settings were already fixed, so 52% stays the result.
- Seven of the 18 requests were never met. The app shows them too.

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
python -m cb.repeat sealed qwen3.5-4b
```

This takes the stored AI answers of the first run, does everything after them again from nothing, and compares every verdict. `python -m unittest discover tests` runs the tests. `python -m cb.textbook` compares both simulators with textbook formulas.

## Limits

- Small analog circuits up to 9 V: at most 10 parts, only resistors, capacitors, diodes, transistors and one kind of op-amp.
- The op-amp is a simple model with the main numbers of one datasheet. No noise, no temperature.
- Boards: two layers, up to about 20 parts, one connector, no mounting holes. KiCad finds no rule errors, which does not mean an engineer has reviewed them.

See [EXPLAIN.md](EXPLAIN.md) for how it works, [SKILLS.md](SKILLS.md) for what each part achieved, [PLAN.md](PLAN.md) for decisions and earlier work by others, and [CREDITS.md](CREDITS.md) for licences.
