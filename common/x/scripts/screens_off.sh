#!/usr/bin/env bash
set -euo pipefail

# Let the triggering key/button release before blanking, otherwise that input
# event immediately wakes the displays again. Any later input wakes them.
sleep 0.3
xset dpms force off
