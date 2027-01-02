set -eu
python packaging/trial48/aging.py --engine "$RUNNER_TEMP/engine" --out "$RUNNER_TEMP/trial" --hours 50
