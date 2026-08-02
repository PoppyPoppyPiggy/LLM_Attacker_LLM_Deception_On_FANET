//
// N1-1 — Static OMNeT++/INET FANET baseline (T3 Diamond / Partial Mesh, M0 static, AODV).
//
// Seven logical FANET nodes only (per docs/FANET_SCENARIO_AND_GRAPH_MODEL.md). Pod-internal
// DVD components (FC, MAVProxy control harness, simulator) and the Decoy VIP are NOT radio nodes.
// The T3 adjacency arises from node positions + the radio model (FreeSpacePathLoss + sensitivity),
// NOT from hardcoded graph edges. IEEE 802.11 Ad Hoc MAC + AODV on-demand routing.
//
package fanet;

import inet.node.aodv.AodvRouter;
import inet.networklayer.configurator.ipv4.Ipv4NetworkConfigurator;
import inet.networklayer.ipv4.RoutingTableRecorder;
import inet.physicallayer.wireless.unitdisk.UnitDiskRadioMedium;
import inet.node.inet.StandardHost;
import inet.node.ethernet.Eth100M;
import inet.common.scenario.ScenarioManager;

network FanetT3Network
{
    parameters:
        @display("bgb=650,650");
    submodules:
        radioMedium: UnitDiskRadioMedium {
            @display("p=60,60;is=s");
        }
        // Timed network-condition changes for mission profiles N2/N3 (empty = no-op for N0/N1).
        scenarioManager: ScenarioManager {
            @display("p=60,240;is=s");
        }
        configurator: Ipv4NetworkConfigurator {
            // Assign the N0 FANET identities (10.20.0.x). Forwarding is set per role in the .ini.
            // NOTE: `default(...)` (not a hard assignment) so the emulation config
            // (FanetT3EmuNetwork / emulation.ini) can REPLACE this with its own
            // wlan0+eth0 address map. Standalone T3-M0/M1 configs do NOT override,
            // so they receive this exact value — their addressing is UNCHANGED.
            config = default(xml("<config>"
                + "<interface hosts='GCS' address='10.20.0.1'   netmask='255.255.255.0'/>"
                + "<interface hosts='MD1' address='10.20.0.11'  netmask='255.255.255.0'/>"
                + "<interface hosts='MD2' address='10.20.0.12'  netmask='255.255.255.0'/>"
                + "<interface hosts='MD3' address='10.20.0.13'  netmask='255.255.255.0'/>"
                + "<interface hosts='MD4' address='10.20.0.14'  netmask='255.255.255.0'/>"
                + "<interface hosts='HD1' address='10.20.0.99'  netmask='255.255.255.0'/>"
                + "<interface hosts='ATT' address='10.20.0.200' netmask='255.255.255.0'/>"
                + "</config>"));
            @display("p=60,120;is=s");
        }
        routingTableRecorder: RoutingTableRecorder {
            @display("p=60,180;is=s");
        }
        // Seven FANET radio nodes (AodvRouter = AdhocHost + AODV).
        GCS: AodvRouter { @display("p=300,600;i=misc/town"); }
        MD1: AodvRouter { @display("p=140,150;i=misc/drone"); }
        MD2: AodvRouter { @display("p=300,300;i=misc/drone"); }
        MD3: AodvRouter { @display("p=210,450;i=misc/drone"); }
        MD4: AodvRouter { @display("p=390,450;i=misc/drone"); }
        HD1: AodvRouter { @display("p=460,150;i=misc/drone"); }
        ATT: AodvRouter { @display("p=300,0;i=misc/node"); }
    // Wireless-only network: nodes communicate over the radio medium, not NED
    // links. `allowunconnected` permits the external `ethg` gates that appear ONLY
    // when an emulation config sets numEthInterfaces>0 (emulation.ini); the M0/M1
    // standalone configs add no such gates, so this has no effect on them.
    connections allowunconnected:
}

//
// Emulation variant: adds two boundary endpoint hosts (md1Ext, gcsExt) connected by
// a simulated Ethernet link to the AODV gateway nodes MD1 (uav[0]) and GCS. The
// endpoints carry real host/TAP traffic into the simulation (their eth[0] is set to
// ExtUpperEthernetInterface in emulation.ini); MD1/GCS get a normal Ethernet
// interface (eth[0]) here via the ethg++ connection and forward IP eth0<->wlan0.
// The standalone FanetT3Network above is UNCHANGED (used by the M0/M1 configs).
//
network FanetT3EmuNetwork extends FanetT3Network
{
    submodules:
        md1Ext: StandardHost { @display("p=60,150;i=device/pc"); }
        gcsExt: StandardHost { @display("p=200,600;i=device/pc"); }
    connections:
        MD1.ethg++ <--> Eth100M <--> md1Ext.ethg++;
        GCS.ethg++ <--> Eth100M <--> gcsExt.ethg++;
}
