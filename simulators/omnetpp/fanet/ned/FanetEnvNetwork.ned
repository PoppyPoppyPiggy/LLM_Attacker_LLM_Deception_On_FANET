//
// FanetEnvNetwork — the minimum FANET communication environment.
//
// FIVE UAV communication nodes and nothing else. Node identity here is positional only
// (uavNode[0..4]); the mapping to DVD platforms lives in the evaluator manifest and is NEVER
// visible inside this network. No node carries a mission/honeydrone/decoy role, and all five
// take identical radio, MAC, routing, queue and application settings.
//
// Positions are NOT defined here. They come from BonnMotion traces converted from the DVD
// flight controllers' own MAVLink GLOBAL_POSITION_INT — the DVD execution layer is the
// ground truth for where a UAV is. This network never generates a coordinate.
//
// Radio: IEEE 802.11 ad hoc (Ieee80211ScalarRadioMedium + the AdhocHost default
// Ieee80211Interface), i.e. real CSMA/CA with contention, backoff, ACK, retransmission and
// SNIR-based reception over FreeSpacePathLoss. Configured once, from INET's own
// examples/manetrouting settings; it is NOT tuned to produce any particular delivery ratio.
//
// FanetT3Network (UnitDiskRadio + AckingMac) is kept untouched for pipeline regression.
//
package fanet;

import inet.node.aodv.AodvRouter;
import inet.networklayer.configurator.ipv4.Ipv4NetworkConfigurator;
import inet.networklayer.ipv4.RoutingTableRecorder;
import inet.physicallayer.wireless.ieee80211.packetlevel.Ieee80211ScalarRadioMedium;

network FanetEnvNetwork
{
    parameters:
        @display("bgb=1200,1200");
    submodules:
        radioMedium: Ieee80211ScalarRadioMedium {
            @display("p=60,60;is=s");
        }
        configurator: Ipv4NetworkConfigurator {
            config = default(xml("<config>"
                + "<interface hosts='**' address='10.20.0.x' netmask='255.255.255.0'/>"
                + "</config>"));
            @display("p=60,120;is=s");
        }
        routingTableRecorder: RoutingTableRecorder {
            @display("p=60,180;is=s");
        }
        // Five identical UAV communication nodes. AodvRouter = AdhocHost + AODV.
        uavNode[5]: AodvRouter {
            @display("i=misc/drone");
        }
    connections allowunconnected:
}
