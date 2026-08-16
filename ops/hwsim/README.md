# ops/hwsim — persistent virtual radios for the FANET

The FANET needs **7 node radios** from `mac80211_hwsim`: one ground station, five aircraft
(`md1..md4`, `hd1`) and one FANET test ingress. The count is not written here twice — it comes
from `config/wireless_scenario.yaml` and `make fanet-bootstrap` derives it from that file.

`mac80211_hwsim` also creates the global `hwsim0` monitor netdev. It is a netdev, not a phy,
and is **never** part of the count.

The radio count is a **module parameter**, so changing it requires unloading the driver. That
is why this survives a reboot through a modprobe.d file rather than through a command someone
has to remember.

**This project never writes to `/etc`.** The two files here are the exact content to install;
the commands below are what the operator runs after reading them.

## Install

    sudo install -m 0644 -o root -g root \
      ops/hwsim/mac80211_hwsim.conf /etc/modprobe.d/mac80211_hwsim.conf
    sudo install -m 0644 -o root -g root \
      ops/hwsim/fanet-hwsim.modules /etc/modules-load.d/fanet-hwsim.conf

`modprobe.d` supplies `radios=7` whenever the driver loads; `modules-load.d` makes systemd load
it at boot. Both are needed: the first alone leaves the driver unloaded until something asks
for it, and the second alone loads it with the driver's default of two radios.

## Load it now, without rebooting

    sudo modprobe mac80211_hwsim radios=7

If the driver is **already loaded with a different count**, do not unload it blindly — a live
plane has phys inside container namespaces and wmediumd modelling the medium between them.
Check first:

    make fanet-bootstrap RUN_ID=<id>

It refuses, and says so, unless all of these hold: FANET down, no `wf-*` containers, no
`wmediumd`, no `olsrd`, no capture process. When they do:

    sudo modprobe -r mac80211_hwsim && sudo modprobe mac80211_hwsim radios=7

## Verify

    ls -l /sys/class/ieee80211/*/device/driver | grep -c mac80211_hwsim   # -> 7
    make fanet-bootstrap RUN_ID=<id>                                      # -> READY

Counting `iw dev` output is **not** the check: it counts interfaces, not phys, and it cannot
tell a hwsim radio from a physical card. The driver symlink under `/sys/class/ieee80211/` is
what decides ownership, and it is what `fanet_bootstrap.py` reads.

## Remove

    sudo rm -f /etc/modules-load.d/fanet-hwsim.conf
    sudo rm -f /etc/modprobe.d/mac80211_hwsim.conf
    sudo modprobe -r mac80211_hwsim        # only with the FANET down; see above

## What this does not touch

`mac80211_hwsim` creates its own virtual phys. Physical Wi-Fi interfaces belong to other
drivers, are never counted as FANET radios, and are never reconfigured, renamed, moved into a
namespace or brought down by anything in this repository.
