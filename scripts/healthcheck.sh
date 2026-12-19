#!/usr/bin/env bash
# Healthy only when IRIS is up and BasketGuard's first setup has finished (container-install.sh).
[ -f /home/irisowner/.basketguard-ready ] && /irisHealth.sh
