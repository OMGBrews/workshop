.PHONY: check test links json lint

# The one public, standalone verification suite. Keep this list explicit:
# Public scripts and regression fixtures are checked without private consumers.
check: test links json lint

test:
	bash tests/run-tests.sh
	bash Tools/check-agent-surfaces.sh .
	bash Tools/check-definition-of-done.sh . --conformant
	bash Tools/check-verification-cadence.sh . --strict

links:
	bash Tools/check-markdown-links.sh .

json:
	@set -e; files=$$(mktemp); trap 'rm -f "$$files"' EXIT; \
	find . -path ./.git -prune -o -name '*.json' -type f -print0 >"$$files"; \
	test -s "$$files" || { echo "No JSON files found" >&2; exit 1; }; \
	xargs -0 -n1 python3 -m json.tool <"$$files" >/dev/null

lint:
	python3 -c "import ast, pathlib; [ast.parse(p.read_text()) for p in pathlib.Path('Tools').glob('*.py')]"
	shellcheck docs/templates/cloud-sessions/harness-signals.sh docs/templates/cloud-sessions/agent-session-start.sh docs/templates/cloud-sessions/session-start.sh Tools/check-agent-surfaces.sh Tools/cloud-git-lfs.sh Tools/check-command-signal-hygiene.sh Tools/check-definition-of-done.sh Tools/check-docs-work-conformance.sh Tools/check-task-dependencies.sh Tools/check-verification-cadence.sh Tools/check-markdown-links.sh Tools/check-skill-roster-freshness.sh Tools/docs-only-diff.sh Tools/migrate-kaizen-journal.sh Tools/migrate-task-format.sh Tools/normalize-remote.sh Tools/rewrite-moved-markdown-links.sh Tools/sync-skill-symlinks.sh Tools/sync-rules-symlinks.sh Tools/claude-attribution-guard.sh Tools/configure-workshop-hooks.sh Tools/hooks/commit-msg Tools/hooks/post-checkout Tools/hooks/post-merge Tools/hooks/post-rewrite Tools/devcontainer/build/lib.sh Tools/devcontainer/build/finalize-claude.sh Tools/devcontainer/build/setup.sh Tools/devcontainer/build/harness-claude.sh Tools/devcontainer/build/harness-codex.sh Tools/devcontainer/build/harness-omp.sh Tools/ci/install-check-tools.sh Tools/devcontainer/connect.sh Tools/devcontainer/install-packages.sh Tools/devcontainer/install-toolchain.sh Tools/devcontainer/post_install.sh Tools/devcontainer/update-harnesses.sh Tools/devcontainer/validate_setup.sh .agents/skills/task-finalize/task-history-baseline.sh tests/*.sh
