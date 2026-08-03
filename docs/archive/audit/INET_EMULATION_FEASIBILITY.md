# INET EMULATION FEASIBILITY — DVD MAVLink through OMNeT FANET (2026-07-31)

Goal: replace `Companion → bootstrap-mgmt → swarm-gcs` with
`Companion → OMNeT external ingress → INET 802.11/AODV → OMNeT external egress →
swarm-gcs`, using **real** INET emulation (no synthetic bridge). Investigated the
installed INET 4.5 before implementing. **Verdict: BLOCKED by host capabilities.**

## What INET 4.5 provides (source present)
- `RealTimeScheduler` (`src/inet/common/scheduler/`) — **compiled in** (22 symbols
  in `libINET.so`); base module, not gated by the emulation feature.
- Emulation modules (`src/inet/emulation/…`): `ExtEthernetTapDevice`,
  `ExtUpperEthernetInterface`, `ExtUpperIeee80211Interface`, `ExtLowerUdp`,
  `ExtIpv4TunDevice`, etc. Examples: `examples/emulation/{extclient,extserver,pinger,traceroute}`.

## Blockers (evidence)
1. **Emulation feature is DISABLED in this build.** `.oppfeaturestate`:
   `NetworkEmulationSupport enabled="false"`. `ExtLowerUdp`/`Ext*` symbols **absent
   from `libINET.so`** (count 0). → the external-interface modules are not usable
   without recompiling INET (feature needs `libpcap-dev`).
2. **TAP creation requires root/CAP_NET_ADMIN — unavailable.**
   `ip tuntap add … tap` → `ioctl(TUNSETIFF): Operation not permitted`;
   `/proc/self/status CapEff=0000000000000000`; **`sudo` not available**. The only
   modules that carry a packet *through the simulated wireless* (`ExtEthernetTapDevice`
   / `ExtUpperIeee80211Interface`) are TAP-backed → need CAP_NET_ADMIN.
3. **Raw sockets / pcap** for the ExtInterface also need
   `setcap cap_net_raw,cap_net_admin=eip $(which opp_run)` or root (INET README) —
   not possible here.
4. `ExtLowerUdp` uses plain unprivileged UDP sockets (no root) but bridges at the
   transport boundary — it does **not** route through the 802.11 medium, so it can't
   meet the "packet traverses OMNeT wireless/AODV" requirement even if recompiled.

`/dev/net/tun` exists (crw-rw-rw-) but opening it is not enough — `TUNSETIFF` needs
CAP_NET_ADMIN. `mac80211_hwsim` absence is a separate DVD-wifi issue, not the cause here.

## Remediation required (host admin, one-time)
1. Recompile INET 4.5 with emulation: `opp_featuretool enable NetworkEmulationSupport`
   then rebuild (`make`); needs `libpcap-dev`.
2. Grant `opp_run` capabilities: `sudo setcap cap_net_raw,cap_net_admin=eip
   $(which opp_run)` (or run `opp_run` under root). Requires sudo/admin.
3. Allow TAP creation for the run (CAP_NET_ADMIN).

## Minimal correct design (ready once remediated — NOT built here)
- New emulation config `simulators/omnetpp/fanet/*_emu.ini`:
  `scheduler-class = "inet::RealTimeScheduler"`; give `uav[0]` and `gcs` a link-layer
  external interface (`ExtEthernetTapDevice`) bridged to host TAPs `tap-uav0`,`tap-gcs`.
- Host: create the TAPs, move/route them into the MD1-companion and swarm-gcs
  reachability; companion `mavlink-routerd` → `tap-uav0`; `tap-gcs` → `swarm-gcs:14560`.
- Verify vertical path with ONE MD1 heartbeat: same SYSID/COMPID/msgid/seq at
  companion-out, OMNeT ingress, OMNeT egress, receiver-in; **OMNeT stop ⇒ reception
  stops; restart ⇒ resumes; wireless partition of uav[0] ⇒ only SYSID 1 lost.**
  Then replicate MD2–HD1 by config; remove the bootstrap-mgmt MAVLink path.
- Keep **mobility** (SITL position → OMNeT) a separate control channel from the MAVLink
  data plane, to avoid the position↔FANET dependency loop.

## Status
`OMNET_DVD_INTEGRATED = NOT IMPLEMENTED — BLOCKED (host capabilities)`. Not a design
gap: the correct INET-emulation path is identified; it cannot run without INET
emulation compiled + CAP_NET_ADMIN/root. No synthetic bridge was built (per policy).

---
## UPDATE 2026-07-31 — host remediation COMPLETE; emulation bring-up in progress
Host blockers from above are now CLEARED (sudo authorised for host-admin only):
- `libpcap-dev` installed; INET rebuilt with `NetworkEmulationSupport=true` →
  `libINET.so` now exports `RealTimeScheduler`, `ExtLowerEthernetInterface`,
  `ExtEthernetTapDevice`, `ExtLowerUdp` (verified via `nm`).
- **Standalone FANET regression still PASSES** (`T3-M0-AODV`: MD1 10/MD2 8/GCS 5/HD1 3).
- `setcap cap_net_raw,cap_net_admin=eip` on `opp_run` + `opp_run_release` (verified `getcap`).
- TAPs `tap-uav0`, `tap-gcs` created (user-owned, up).
- `AodvRouter` supports `eth[]` ext interfaces via INI only — confirmed. Minimal
  NED change: `FanetT3Network.ned` connections block set to `allowunconnected`
  (official INET emulation pattern; no effect on the standalone configs — regression re-verified).
- Integration config `simulators/omnetpp/fanet/emulation.ini` (`[Config T3-EMU-MD1]`,
  `scheduler-class="inet::RealTimeScheduler"`, `MD1.eth[0]`/`GCS.eth[0]` =
  `ExtLowerEthernetInterface` on the TAPs).

### UPDATE 2 (2026-07-31) — addressing resolved to a topology finding; init gate NOT passed
Followed INET's `videostreaming` showcase pattern (`ExtUpperEthernetInterface` +
`copyFromExt`, host TAP gets an IP via `scripts/fanet_emu_net.sh`). Resolved, in
order: NED `allowunconnected` (done earlier); ethernet MAC params
(`eth[*].mac.duplexMode`, `bitrate`, `fcsMode`/`crcMode` = computed); TAP now opens
(carrier UP). **Remaining, root cause found:** the IPv4 configurator still fails
`Failed to find address prefix … for GCS.eth0 and 0 other interface(s)` because in
the showcase the ext interface's `ethg` is **wired to an in-sim Ethernet switch**
(`host1.ethg++ <--> switch1`), so it sits on a real sim subnet. On our **wireless
AODV** boundary node the ext `eth0` gate is **isolated** (the sim medium is 802.11,
not Ethernet), so the configurator can't place it. This is a **topology design
item**, not a parameter: the external Ethernet interface and the wireless medium
must be bridged (e.g. the ext node forwards eth0→wlan0 at IP with the configurator
told to skip the isolated ext interface, or a small helper/relay node). Per the
task's §9 gate, the failed init means DO NOT proceed to Docker wiring yet.
Standalone `T3-M0-AODV` regression still PASS after all NED/ini work.

Files (uncommitted): `simulators/omnetpp/fanet/emulation.ini` (`[Config T3-EMU-MD1]`),
`FanetT3Network.ned` (+1 line `allowunconnected`), `scripts/fanet_emu_net.sh`.
TAPs + `opp_run` caps left in place for continuation.

### UPDATE 3 (2026-07-31) — correct gateway topology built; init still blocked on configurator subnet-grouping
Applied the correct **(b)** topology (not `.mrt`): new derived network
`FanetT3EmuNetwork extends FanetT3Network` adds two boundary endpoint hosts
(`md1Ext`, `gcsExt` = StandardHost) connected by a **direct `Eth100M` Ethernet link**
to the AODV gateways (`MD1.ethg++ <--> Eth100M <--> md1Ext.ethg++`, same for GCS).
`md1Ext/gcsExt.eth[0]` = `ExtUpperEthernetInterface` on the TAPs; `MD1/GCS.eth[0]`
= normal Ethernet (auto-created by the `ethg++` connection); gateways forward
eth0<->wlan0. Standalone `FanetT3Network` is untouched (regression still PASS).
Resolved: NED gate, MAC params, endpoint links initialize, TAPs open (carrier UP),
`md1Ext/gcsExt.eth0` correctly get their IP from the TAP.

**Remaining blocker (well-characterized, config-resistant):** with the configurator
kept ON (§4), it **groups the gateway's `eth0` into the same subnet as its `wlan0`**
(constraint `10.20.0.1/32`, netmask /24) → `Failed to find address prefix for
GCS.eth0 and 1 other`. The `UnitDiskRadio` wireless "link" isn't separable from the
added Ethernet link during configuration, so the mixed wireless+wired node's two
interfaces collide. Tried and rejected: static XML addresses, `copyFromExt`, /30 and
/24 edges, endpoints-in-XML, and `among`-scoped subnets — all hit the same grouping.
Needs a deeper INET fix (source-level: why `determineWirelessLinks`/neighbor
collection groups `eth0` with `wlan0` on a node that has both), not a value tweak.
Per §5, init FAIL ⇒ Docker wiring NOT started. Files: `FanetT3Network.ned`
(+derived net), `emulation.ini`, `scripts/fanet_emu_net.sh`. TAPs + caps kept.

### UPDATE 4 (2026-07-31) — source-level root cause (per §3; NO source edit)
Applied the official `<wireless hosts='…' interfaces='wlan0'/>` element (verified it
exists: `L3NetworkConfiguratorBase::getWirelessId`, `getChildrenByTagName("wireless")`)
+ eth-first rule order + `copyFromExt` endpoints (/30). **Still** the same
`Failed to find address prefix … for GCS.eth0` — the `<wireless>` grouping did not
stop the gateway's `eth0` from being merged into the wireless subnet.
Root cause read from the INET 4.5 source (`L3NetworkConfiguratorBase.cc`):
`extractWirelessNeighbors()` calls `extractDeviceNeighbors()` for a node deemed a
"bridge node" (`isBridgeNode = !routingTable || !interfaceTable`), and the latter
walks that node's WIRED interfaces into the SAME link — so a node carrying both
`wlan0` and `eth0` can have its `eth0` (and the attached endpoint) pulled into the
wireless LAN. The `<wireless>` element only controls wireless-id grouping, not this
wired-neighbor recursion, so it does not override the behavior for the UnitDiskRadio
adhoc gateway. **No config permutation tried (static/copyFromExt/among/wireless//30//24,
eth-first order) avoids it.** Source is NOT modified (per §3).

**Likely real fix (design decision for the researcher):** don't co-locate `eth0` and
`wlan0` on the SAME AODV node — insert a tiny wired router/relay between the endpoint
and the AODV node (endpoint <-> Eth <-> wiredRouter <-> Eth <-> AODVnode.eth0 |
AODVnode.wlan0), or accept a switch-segment; that keeps the AODV node wireless-only
for the configurator's link extraction. Alternatively use a configurator variant /
manual link declaration if one exists. Standalone `T3-M0-AODV` regression still PASS.

**(superseded)** Current work item (bring-up not yet clean): the IPv4 configurator fails to
assign the external interface bound to a bare TAP —
`Ipv4NetworkConfigurator: Failed to find address prefix … for GCS.eth0` (the
`upperLayerOut` abort after it is a teardown cascade, not the cause). Needs the
INET-correct addressing for an ext-iface-on-TAP (e.g. give the host TAP an IP +
`copyConfiguration="copyFromExt"`, or a routing-file, or exclude eth from the
configurator and assign the module address directly). AFTER that: Docker netns/veth
wiring (companion↔tap-uav0, tap-gcs↔swarm-gcs), MD1 packet-correlation + causal
tests, then 5-UAV expansion. `OMNET_DVD_INTEGRATED` remains **NOT PROVEN** until the
MD1 vertical path passes.

---
## Pre-state record (2026-07-31, before host remediation)
```
git: 14 changes; branch feat/a3-multi-uav
docker: 16 running containers
opp_run ELF: /home/user/omnetpp-6.0.3/bin/opp_run
getcap opp_run: 
/dev/net/tun: crw-rw-rw- 1 root root 10, 200 Jul 18 21:04 /dev/net/tun
libINET.so pre-rebuild: sha256 aac8f3702322537d size 63931080
NetworkEmulationSupport: disabled (pre)
ip links (brief):
  lo UNKNOWN
  eth0 UP
  docker0 DOWN
  br-da9082477b16 UP
  br-1b29f706ce1b UP
  br-86319344188c UP
  br-8e0cd3cf0051 UP
  br-0c19df8c80b9 UP
  br-bf0da8ac4cd0 UP
  vethc0683e3@if2 UP
  veth02511e5@if2 UP
  veth273260b@if2 UP
  veth726700f@if2 UP
  veth0b4adca@if2 UP
  veth0372d50@if2 UP
  vethea00d28@if2 UP
  vethee7ca52@if2 UP
  veth267a807@if2 UP
  vethcba4b0e@if2 UP
  vethad504a9@if2 UP
default route: default via 172.23.240.1 dev eth0 proto kernel 
```
