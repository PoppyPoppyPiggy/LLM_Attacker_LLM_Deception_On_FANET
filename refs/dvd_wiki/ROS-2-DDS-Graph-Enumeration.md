<i>Passively and actively enumerate every node, topic, service, and message type in the live ROS 2 graph.</i>

[Damn Vulnerable Drone](/nicholasaleks/Damn-Vulnerable-Drone) > [Attack Scenarios](/nicholasaleks/Damn-Vulnerable-Drone/wiki/Attack-Scenarios) > Reconnaissance > ROS 2 DDS Graph Enumeration

# Description

ROS 2 replaces the ROS 1 master with a peer-to-peer DDS discovery protocol (RTPS). Every participant announces itself, its writers (publishers), and its readers (subscribers) on a well-known UDP port range (default 7400 + 250 × domain_id, plus a small offset per participant). Anyone on the network with the right `ROS_DOMAIN_ID` can enumerate the full graph — there is no authentication by default.

This walkthrough shows two complementary techniques:

- **Passive**: sniffing DDS discovery packets with `tcpdump` / Wireshark — no participation in the graph, and no traces left.
- **Active**: joining the graph as a normal node and listing everything with the `ros2` CLI.

The active method is far more readable; the passive method is what you'd use against a target where you can't (or shouldn't) join the graph yourself.

# Resources

- <a href="https://hub.docker.com/r/osrf/ros">ROS 2 Humble Docker Image</a>
- <a href="https://docs.ros.org/en/humble/Tutorials/Beginner-CLI-Tools.html">ROS 2 CLI documentation</a>
- <a href="https://www.wireshark.org/docs/dfref/r/rtps.html">Wireshark RTPS dissector</a>
- <a href="https://www.omg.org/spec/DDSI-RTPS/">OMG DDS-RTPS spec (port mapping)</a>

---

<details>
<summary><strong>⚠️ Solution Guide</strong></summary>

<h3>Step 1. Stand up an attacker container on the simulator network</h3>
<p><code>NET_RAW</code> is needed so <code>tcpdump</code> can open a raw socket.</p>

<pre><code class="code mb-3 mt-3">docker pull osrf/ros:humble-desktop
docker run -it --network=simulator --ip=10.13.0.10 \
    --cap-add NET_ADMIN --cap-add NET_RAW \
    --name dds_enumerator osrf/ros:humble-desktop bash
</code></pre>

---

<h3>Step 2. (Passive) Sniff DDS discovery on the bridge</h3>
<p>DDS discovery ports are domain-dependent: <code>7400 + 250 × domain_id</code> (plus a small per-participant offset). The lab runs <code>ROS_DOMAIN_ID=42</code>, so discovery lands at <code>7400 + 250×42 = 17900</code> — the lab containers listen on <strong>17910–17915</strong>. The common <code>7400–7700</code> filter is the <strong>domain-0</strong> range and captures nothing here. Listen across the domain-42 discovery range instead:</p>

<pre><code class="code mb-3 mt-3">apt-get update &amp;&amp; apt-get install -y tcpdump
tcpdump -i any 'udp portrange 17900-18200' -nn -v
</code></pre>

<p>You should see UDP traffic between <code>10.13.0.3</code> (companion-computer) and <code>10.13.0.5</code> (simulator). Each burst contains:</p>
<ul>
  <li><code>DATA(p)</code> participant announcements (one per node)</li>
  <li><code>DATA(w)</code> writer (publisher) announcements (one per topic published)</li>
  <li><code>DATA(r)</code> reader (subscriber) announcements (one per topic subscribed)</li>
</ul>
<p>You can identify these by their RTPS submessage IDs, but <code>tcpdump</code> alone won't decode the payload. For payload inspection, use Wireshark with the RTPS dissector (see Step 5).</p>

---

<h3>Step 3. (Active) Join the graph and use the ros2 CLI</h3>
<p>Configure the attacker container so it joins the same domain and Cyclone DDS unicast graph as the lab:</p>

<pre><code class="code mb-3 mt-3"># osrf/ros:humble-desktop ships only rmw_fastrtps_cpp; install the Cyclone RMW
# or every ros2 command aborts with "librmw_cyclonedds_cpp.so: cannot open
# shared object file".
apt-get update &amp;&amp; apt-get install -y ros-humble-rmw-cyclonedds-cpp

cat &gt; /etc/cyclonedds.xml &lt;&lt;'EOF'
&lt;?xml version="1.0" encoding="UTF-8"?&gt;
&lt;CycloneDDS xmlns="https://cdds.io/config"&gt;
  &lt;Domain id="any"&gt;
    &lt;General&gt;
      &lt;AllowMulticast&gt;false&lt;/AllowMulticast&gt;
    &lt;/General&gt;
    &lt;Discovery&gt;
      &lt;Peers&gt;
        &lt;Peer address="10.13.0.3"/&gt;
        &lt;Peer address="10.13.0.5"/&gt;
      &lt;/Peers&gt;
    &lt;/Discovery&gt;
  &lt;/Domain&gt;
&lt;/CycloneDDS&gt;
EOF
export ROS_DOMAIN_ID=42
export RMW_IMPLEMENTATION=rmw_cyclonedds_cpp
export CYCLONEDDS_URI=file:///etc/cyclonedds.xml
source /opt/ros/humble/setup.bash
</code></pre>

<p>Now enumerate:</p>

<pre><code class="code mb-3 mt-3">ros2 node list
ros2 topic list
ros2 service list
ros2 action list
</code></pre>

---

<h3>Step 4. Dig into a specific topic</h3>

<pre><code class="code mb-3 mt-3">ros2 topic info /webcam/image_raw
ros2 topic type /webcam/image_raw
ros2 interface show sensor_msgs/msg/Image
ros2 topic echo /webcam/image_raw --no-arr | head -20
</code></pre>

<p><code>ros2 topic info</code> lists the publishers and subscribers with their QoS settings (which you'll need to match if you want to spoof — see the <a href="/nicholasaleks/Damn-Vulnerable-Drone/wiki/ROS-2-Rogue-Publisher-Injection">ROS 2 Rogue Publisher Injection</a> scenario).</p>

---

<h3>Step 5. Wireshark with the RTPS dissector</h3>
<p>From a host with Wireshark installed and access to the simulator bridge:</p>

<pre><code class="code mb-3 mt-3">sudo wireshark -k -i docker0 -Y rtps
</code></pre>

<p>The <code>rtps</code> display filter shows only DDS-RTPS traffic. Drill into a <code>DATA(p)</code> packet to see the participant GUID, vendor ID, and built-in endpoint mask. Drill into <code>DATA(w)</code> packets to see the topic name, type name, and the full QoS policy block (reliability, durability, history, etc.) — useful for crafting an injector that QoS-matches the legitimate publisher.</p>

---

<h3>Step 6. What an operator can (and can't) do about this</h3>
<p>A vanilla ROS 2 deployment has no defence against any of the above. Defences are:</p>
<ul>
  <li>Run on a segmented network — the attacker has to land on the same L2 broadcast domain (or be listed as a unicast peer) to participate.</li>
  <li>Enable SROS 2 — every participant must present a valid keystore-signed identity. But SROS 2 has its own attack surface — the keystore is usually filesystem-readable to any process on the robot, and there is no certificate revocation flow.</li>
</ul>

</details>