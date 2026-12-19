#!/usr/bin/env bash
# Healthy when IRIS is running and BasketGuard's first setup has finished (container-install.sh).
# Unlike the image's own /irisHealth.sh, an IRIS "alert" status (for example a low-disk warning on
# a small CI runner) does not make the container unhealthy: the dashboard still answers.
[ -f /home/irisowner/.basketguard-ready ] || exit 1
state=$(iris qlist "${ISC_PACKAGE_INSTANCENAME:-IRIS}" | cut -d '^' -f4 | cut -d ',' -f1)
[ "$state" = "running" ]
