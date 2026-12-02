# Contributing

Bug reports and small fixes are welcome.

1. Open an issue first for anything bigger than a bug fix.
2. `pip install -e .` then `python -m unittest discover -s tests -v`.
3. Add a test with every change. Timeouts are tested with a fake clock, so tests stay fast.
4. No new dependencies: the tool uses the standard library only.
5. Keep pull requests focused on one change.
