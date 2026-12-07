# Git Manager project coverage replay

Combine fictional Git, source, and delivery observations into one report. The replay shows the difference between a successful scan that found zero files and a project with no source scan evidence.

From this directory, run with Python 3.10 or later.

```sh
python3 -I -B replay.py
python3 -I -B -m unittest discover -s . -p test_replay.py -v
```

The replay uses only the Python standard library, reads the bundled fixture, and prints JSON. Compare it with the [expected report](fixtures/expected-report.json). See [methods](METHODS.md) for the input format and expected results.
