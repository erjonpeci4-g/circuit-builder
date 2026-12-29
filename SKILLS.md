# Skills shown, where they are, and what each one changed

| Skill | Where | Measured effect |
|---|---|---|
| Checking simulators before trusting them (ngspice, Xyce) | `cb/textbook.py`, `results/textbook.json` | 10 of 10 textbook values matched by both |
| Cross-checking a tool against its official release | `docker/`, `results/xyce710.json` | Xyce 7.10.0 built from source: 94 measurements identical, no verdict changed |
| Writing tasks with measurable targets and reference solutions | `cb/tasks_source.py`, `cb/promises.py`, `tasks/` | 36 requests, 36 references pass, also after the checks were made stricter |
| Building a grader and testing the grader | `cb/grade.py`, `cb/grader_test.py`, `results/grader.json` | 47 of 47 good circuits pass, 42 of 42 wrong ones fail, 21 of them real designs that had fooled an earlier version. Of 500 circuits with one random mistake, 462 fail; the other 38 still meet every requirement |
| Correcting a result after publishing it | `cb/promises.py`, `cb/regrade.py`, `results/regraded/` | A review found holes in the grader. Every request was compared with its checks and the saved designs were graded again: 52% became 41% |
| Catching what a simulator hides | "wakes up" step in `cb/grade.py` | 23 amplifiers wired backwards were all caught, 19 of them only by this power-on step |
| Two simulators as independent judges | `cb/deck.py`, `cb/sim.py`, `compare()` in `cb/grade.py` | In 486 graded results of the sealed test they never disagreed beyond the limits. It guards the result; it did not change it |
| Designing for real parts (Monte Carlo) | `cb/grade.py` | 5 of the 32 misses hit the target with exact parts and failed only here |
| Numeric optimisation (CMA-ES, then shop values) | `cb/tune.py` | One AI answer: 4% to 19% of requests |
| Search over wiring changes | `cb/repair.py` | 20% to 35%; on new kinds 0% to 26% |
| Prompting with similar examples | `cb/propose.py` | 4% to 20% (both with 4 answers and tuning) |
| Running open models on a 6 GB card, staged and resumable | `serve.py`, `round.sh`, `cb/run.py` | Card held only while the model writes, about 3 seconds an answer |
| Strong baseline without AI | `baseline()` in `cb/run.py` | 28%, which puts the 41% in proportion |
| Sealed test, fixed settings, ranges | `cb/score.py`, `cb/versus.py`, PLAN.md | Settings and file fingerprint committed before the first scoring |
| Running untrusted model output safely | `cb/client.py`, `cb/parts.py` | Only R, C, D, Q, U lines are read; no network, limited memory and processes |
| Automatic board layout (KiCad) | `cb/board.py` | 35 of 35 passing designs and all 36 reference circuits laid out with no KiCad rule error and nothing unconnected |
| Reproducibility | `cb/repeat.py`, `results/repeat-sealed.json` | A second full run from the stored AI answers: 162 of 162 circuits and verdicts identical (done with the first grader) |

## Tried, and did not help
- **Feedback to the model.** Telling it what was measured and asking again met 41%, fresh answers without feedback 48% (difference 7 points, 95% range 15 to 0). On the practice requests feedback had looked better, 83% against 72% at the time, so it was kept. A lesson about choosing on 18 requests and one run.
- **The bigger model.** Qwen2.5-Coder 7B met 10 of 18 practice requests, Qwen3.5 4B met 13 (first scoring: 12 and 15).
- **Four answers instead of one, tuning only:** 19% to 20%, too little to be sure of.
- **The AI on familiar kinds of circuit:** search without AI met 56%, the full loop 44%.
