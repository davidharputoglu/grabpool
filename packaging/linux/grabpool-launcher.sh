#!/bin/sh
# Lanceur Grabpool installé par le paquet Linux.
GRABPOOL_HOME="${GRABPOOL_HOME:-@GRABPOOL_HOME@}"
PYTHONPATH="$GRABPOOL_HOME/vendor:$GRABPOOL_HOME${PYTHONPATH:+:$PYTHONPATH}"
export PYTHONPATH
exec python3 -m app "$@"
