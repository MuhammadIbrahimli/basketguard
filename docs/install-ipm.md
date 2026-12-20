# Install BasketGuard with IPM
BasketGuard is also an IPM package ([`module.xml`](https://github.com/MuhammadIbrahimli/basketguard/blob/main/module.xml)), published in the public IPM registry as [`basketguard`](https://pm.community.intersystems.com/packages/basketguard). It needs an SCO instance and installs into its namespace `SC`. On plain IRIS it cannot work, because SCO's tables and KPI API are missing there; use the Docker install above instead.

The SCO image has no IPM yet. Load the installer from [pm.community.intersystems.com](https://pm.community.intersystems.com/packages/zpm/latest/installer) in `%SYS`, then run `zpm "enable -map -globally"` so IPM works in `SC`. The new namespace has no registry configured, so add the public one first, then install:

```objectscript
zn "SC"
zpm "repo -reset-defaults"
zpm "install basketguard"
```

You can also install from a clone with `zpm "load /path/to/basketguard"`, which runs the same package definition.

On a brand-new SCO container the `SuperUser` account must change its password at first login, so REST calls answer 401 until you sign in to the Management Portal once, or run this in `%SYS` (the same line `install.sh` uses):

```objectscript
do ##class(Security.Users).Get("SuperUser",.p) set p("ChangePassword")=0,p("PasswordNeverExpires")=1 do ##class(Security.Users).Modify("SuperUser",.p)
```

The package compiles the classes, copies the data, KPI and dashboard files to `<mgr>/basketguard/`, and runs the same `BasketGuard.Installer.Setup` as `install.sh`.

To check that it worked:

1. `zpm "list"` shows `basketguard` and the installed version (from the registry for `install`, or from the checkout’s `module.xml` for `load`), and the install log ends with `[SC|basketguard] Activate SUCCESS` after eight `KPI BG_...: ok` lines (five business KPIs, three issue KPIs).
2. `curl -u superuser:SYS http://localhost:52773/api/basketguard/health` (your SCO's own web port, 52773 in the contest image) answers 200 with `"status":"ok"`.
3. `curl -u superuser:SYS http://localhost:52773/api/SC/scbi/v1/kpi/values/BG_SupplierOnTime` returns a value (60% on the contest data).
4. http://localhost:52773/api/basketguard/ opens the dashboard.
5. `zpm "basketguard test -only"` runs the `%UnitTest` classes in `tests/unit` (the freshness window, lot choice, the zone plan and the priced decisions) and ends with `Methods: 19 total, 19 passed, 0 failed` and `Test SUCCESS`.

We tested this on a fresh `supplychainorchestrator-community:2026.1-1.7.3` container with IPM 0.10.11: `zpm "install basketguard"` from the public registry, and `zpm "load"` from a clone of this repository with no extra settings, then `zpm "basketguard test -only"` (all passed). Then we ran the test scripts above against it (`BASKETGUARD_PORT=52773`).
