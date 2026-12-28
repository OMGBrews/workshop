#!/usr/bin/env bash
# Warn where a repository's GitHub Actions workflows depart from the guidance
# in docs/verification-cadence.md. Advisory: exit 0 with or without warnings,
# exit 1 for warnings only under --strict, exit 2 when a workflow could not be
# read or the observed runs could not be fetched. Run with --help for options.
set -euo pipefail

# Keep tool code separate from the repository data being checked. A sentinel
# protects a tool directory ending in a newline from command-substitution trim.
script_path="${BASH_SOURCE[0]}"
script_dir="${script_path%/*}"
[[ "$script_dir" != "$script_path" ]] || script_dir=.
script_dir="$(cd -P -- "$script_dir" && printf '%s.' "$PWD")"
script_dir="${script_dir%.}"
exec python3 "$script_dir/check-verification-cadence.py" "$@"
