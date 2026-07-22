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

network FanetT3Network
{
    parameters:
        @display("bgb=650,650");
    submodules:
        radioMedium: UnitDiskRadioMedium {
            @display("p=60,60;is=s");
        }
        configurator: Ipv4NetworkConfigurator {
            // Assign the N0 FANET identities (10.20.0.x). Forwarding is set per role in the .ini.
            config = xml("<config>"
                + "<interface hosts='GCS' address='10.20.0.1'   netmask='255.255.255.0'/>"
                + "<interface hosts='MD1' address='10.20.0.11'  netmask='255.255.255.0'/>"
                + "<interface hosts='MD2' address='10.20.0.12'  netmask='255.255.255.0'/>"
                + "<interface hosts='MD3' address='10.20.0.13'  netmask='255.255.255.0'/>"
                + "<interface hosts='MD4' address='10.20.0.14'  netmask='255.255.255.0'/>"
                + "<interface hosts='HD1' address='10.20.0.99'  netmask='255.255.255.0'/>"
                + "<interface hosts='ATT' address='10.20.0.200' netmask='255.255.255.0'/>"
                + "</config>");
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
}
