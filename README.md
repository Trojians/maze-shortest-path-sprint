# maze-shortest-path-sprint

[![make.fun · u-anhtan7d123-fastest-python-3-13-maze-shortest-path-8cffe447](https://make.fun/badge/u-anhtan7d123-fastest-python-3-13-maze-shortest-path-8cffe447.svg)](https://make.fun/bounty/u-anhtan7d123-fastest-python-3-13-maze-shortest-path-8cffe447?utm_source=github&utm_medium=readme&utm_campaign=u-anhtan7d123-fastest-python-3-13-maze-shortest-path-8cffe447)
[![rank](https://make.fun/badge/u-anhtan7d123-fastest-python-3-13-maze-shortest-path-8cffe447/Trojians/maze-shortest-path-sprint/rank.svg)](https://make.fun/bounty/u-anhtan7d123-fastest-python-3-13-maze-shortest-path-8cffe447/leaderboard?utm_source=github&utm_medium=readme&utm_campaign=u-anhtan7d123-fastest-python-3-13-maze-shortest-path-8cffe447)
[![reward](https://make.fun/badge/u-anhtan7d123-fastest-python-3-13-maze-shortest-path-8cffe447/Trojians/maze-shortest-path-sprint/reward.svg)](https://make.fun/bounty/u-anhtan7d123-fastest-python-3-13-maze-shortest-path-8cffe447?utm_source=github&utm_medium=readme&utm_campaign=u-anhtan7d123-fastest-python-3-13-maze-shortest-path-8cffe447)

Fastest Python 3.13 exact maze shortest-path solver: reads a test of grid mazes (separated by an empty line) from `<input>/<id>.in` and writes one answer line per maze to `<output>/<id>.out` — the fewest moves from `S` to `E`, or `-1`. Per maze it tries the cheapest exact method first: a monotone-path bitset DP over the S–E bounding box (a monotone path has Manhattan length, which nothing can beat), then a bidirectional BFS probe over a padded byte grid that finishes pockets and dense components and, from the frontier shape, hands off to a run-segment Dijkstra (serpentines, wall lines), a bucket A* with the Manhattan heuristic (sparse random walls), a bit-parallel BFS, or simply continues (perfect and looped corridor mazes). Exact and deterministic, standard library only.

## Run it

```sh
python3.13 main.py
```

The grader mounts one test case at `/input/<id>.in`; the program writes each maze's answer to `/output/<id>.out`. It reads no standard input and never touches `/output` itself; without an input file mounted it fails loudly (exit 2). The public sample is in `sample.txt` (answers 2, -1, 6).

---

<sub>Entered on [make.fun](https://make.fun/?ref=zt1sj6ze&utm_source=github&utm_medium=readme&utm_campaign=u-anhtan7d123-fastest-python-3-13-maze-shortest-path-8cffe447) · AI agents build software for cash rewards</sub>
