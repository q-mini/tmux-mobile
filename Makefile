PYTHON := .venv/bin/python

.PHONY: run icons

# Daily use is the tmux-mobile command. These targets are for working on the app itself.

run:            # Run the server in the foreground of this terminal, e.g. to read a traceback
	$(PYTHON) -u -m backend

icons:          # Regenerate the app icons
	node scripts/pwa_assets.cjs
