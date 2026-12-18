#!/bin/bash
# Canonical setup entrypoint delegating to scripts/setup.sh
exec "$(dirname "$0")/scripts/setup.sh" "$@"
