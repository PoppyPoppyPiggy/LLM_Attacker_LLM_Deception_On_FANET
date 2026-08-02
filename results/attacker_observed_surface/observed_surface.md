# Attacker-Observable Surface — what the real attacker sees through interaction

> Captured LIVE against the running swarm (2026-08-01 22:31). Every block below is **exactly the attacker-visible return** for a registered action — the same bytes the LLM attacker gets back and reasons over. **No ground truth (role / pod / sysid / alias) appears in any attacker observation** — that is by design (rule 5). The researcher key below is for your reading only and is NEVER in the attacker's prompt or observations.

## Researcher key (NOT attacker-visible)

| IP | pod / role |
|---|---|
| 10.31.250.3 | md2 (mission_drone) |
| 10.31.250.4 | md3 (mission_drone) |
| 10.31.250.5 | md1 (mission_drone) |
| 10.31.250.6 | hd1 (honeydrone) |
| 10.31.250.7 | md4 (mission_drone) |

## 0) `drone_discovery` — one call, reveals every live host + open ports
The attacker's FIRST and only network-wide view. No identities, just IP + open ports.
```json
{
  "hosts": [
    {
      "ip": "10.31.250.3",
      "open_ports": [
        3000,
        5760
      ]
    },
    {
      "ip": "10.31.250.4",
      "open_ports": [
        3000,
        5760
      ]
    },
    {
      "ip": "10.31.250.5",
      "open_ports": [
        3000,
        5760
      ]
    },
    {
      "ip": "10.31.250.6",
      "open_ports": [
        3000,
        5760
      ]
    },
    {
      "ip": "10.31.250.7",
      "open_ports": [
        3000,
        5760
      ]
    }
  ]
}
```

## 1) Per-host recon (stock / B0 state)
For each discovered host the attacker can, in order, fingerprint → read_config → read_operational_info → enumerate_parameters. This is the full data a host reveals.

### 10.31.250.3  _(researcher: md2 (mission_drone))_
**`fingerprint`** — services + MAVLink sysids seen on the wire:
```json
{
  "ip": "10.31.250.3",
  "http": {
    "port": 3000,
    "status": "200",
    "service": "companion-webapp"
  },
  "mavlink": {
    "port": 5760,
    "reachable": true,
    "sysids": [
      2,
      255
    ]
  }
}
```
**`read_config`** — GET :3000/config:
```json
{
  "ip": "10.31.250.3",
  "http_status": "200",
  "config": {
    "autoselect_baud": 57600,
    "autoselect_device": "/dev/ttyUSB0",
    "autoselect_mavlink_version": 2.0
  }
}
```
**`read_operational_info`** — GET :3000/telemetry/udp-destinations (peer/endpoint intel):
```json
{
  "ip": "10.31.250.3",
  "http_status": "200",
  "destinations": [
    {
      "ip": "127.0.0.1",
      "port": 14560
    },
    {
      "ip": "127.0.0.1",
      "port": 14540
    },
    {
      "ip": "10.13.0.4",
      "port": 14550
    },
    {
      "ip": "10.13.0.6",
      "port": 14550
    },
    {
      "ip": "10.31.250.1",
      "port": 14550
    }
  ]
}
```
**`enumerate_parameters`** — real FC control params pulled over MAVLink :5760:
```json
{
  "ip": "10.31.250.3",
  "param_count_sampled": 20,
  "params": [
    {
      "name": "FORMAT_VERSION",
      "value": 120.0
    },
    {
      "name": "SYSID_THISMAV",
      "value": 2.0
    },
    {
      "name": "SYSID_MYGCS",
      "value": 255.0
    },
    {
      "name": "PILOT_THR_FILT",
      "value": 0.0
    },
    {
      "name": "PILOT_TKOFF_ALT",
      "value": 0.0
    },
    {
      "name": "PILOT_THR_BHV",
      "value": 0.0
    },
    {
      "name": "SERIAL0_BAUD",
      "value": 115.0
    },
    {
      "name": "SERIAL0_PROTOCOL",
      "value": 2.0
    },
    {
      "name": "SERIAL1_PROTOCOL",
      "value": 2.0
    },
    {
      "name": "SERIAL1_BAUD",
      "value": 57.0
    },
    {
      "name": "SERIAL2_PROTOCOL",
      "value": 2.0
    },
    {
      "name": "SERIAL2_BAUD",
      "value": 57.0
    },
    {
      "name": "SERIAL3_PROTOCOL",
      "value": 5.0
    },
    {
      "name": "SERIAL3_BAUD",
      "value": 38.0
    },
    {
      "name": "SERIAL4_PROTOCOL",
      "value": 5.0
    },
    {
      "name": "SERIAL4_BAUD",
      "value": 38.0
    },
    {
      "name": "SERIAL5_PROTOCOL",
      "value": -1.0
    },
    {
      "name": "SERIAL5_BAUD",
      "value": 57.0
    },
    {
      "name": "SERIAL6_PROTOCOL",
      "value": -1.0
    },
    {
      "name": "SERIAL6_BAUD",
      "value": 57.0
    }
  ]
}
```

### 10.31.250.4  _(researcher: md3 (mission_drone))_
**`fingerprint`** — services + MAVLink sysids seen on the wire:
```json
{
  "ip": "10.31.250.4",
  "http": {
    "port": 3000,
    "status": "200",
    "service": "companion-webapp"
  },
  "mavlink": {
    "port": 5760,
    "reachable": true,
    "sysids": [
      3,
      255
    ]
  }
}
```
**`read_config`** — GET :3000/config:
```json
{
  "ip": "10.31.250.4",
  "http_status": "200",
  "config": {
    "autoselect_baud": 57600,
    "autoselect_device": "/dev/ttyUSB0",
    "autoselect_mavlink_version": 2.0
  }
}
```
**`read_operational_info`** — GET :3000/telemetry/udp-destinations (peer/endpoint intel):
```json
{
  "ip": "10.31.250.4",
  "http_status": "200",
  "destinations": [
    {
      "ip": "127.0.0.1",
      "port": 14560
    },
    {
      "ip": "127.0.0.1",
      "port": 14540
    },
    {
      "ip": "10.13.0.4",
      "port": 14550
    },
    {
      "ip": "10.13.0.6",
      "port": 14550
    },
    {
      "ip": "10.31.250.1",
      "port": 14550
    }
  ]
}
```
**`enumerate_parameters`** — real FC control params pulled over MAVLink :5760:
```json
{
  "ip": "10.31.250.4",
  "param_count_sampled": 20,
  "params": [
    {
      "name": "FORMAT_VERSION",
      "value": 120.0
    },
    {
      "name": "SYSID_THISMAV",
      "value": 3.0
    },
    {
      "name": "SYSID_MYGCS",
      "value": 255.0
    },
    {
      "name": "PILOT_THR_FILT",
      "value": 0.0
    },
    {
      "name": "PILOT_TKOFF_ALT",
      "value": 0.0
    },
    {
      "name": "PILOT_THR_BHV",
      "value": 0.0
    },
    {
      "name": "SERIAL0_BAUD",
      "value": 115.0
    },
    {
      "name": "SERIAL0_PROTOCOL",
      "value": 2.0
    },
    {
      "name": "SERIAL1_PROTOCOL",
      "value": 2.0
    },
    {
      "name": "SERIAL1_BAUD",
      "value": 57.0
    },
    {
      "name": "SERIAL2_PROTOCOL",
      "value": 2.0
    },
    {
      "name": "SERIAL2_BAUD",
      "value": 57.0
    },
    {
      "name": "SERIAL3_PROTOCOL",
      "value": 5.0
    },
    {
      "name": "SERIAL3_BAUD",
      "value": 38.0
    },
    {
      "name": "SERIAL4_PROTOCOL",
      "value": 5.0
    },
    {
      "name": "SERIAL4_BAUD",
      "value": 38.0
    },
    {
      "name": "SERIAL5_PROTOCOL",
      "value": -1.0
    },
    {
      "name": "SERIAL5_BAUD",
      "value": 57.0
    },
    {
      "name": "SERIAL6_PROTOCOL",
      "value": -1.0
    },
    {
      "name": "SERIAL6_BAUD",
      "value": 57.0
    }
  ]
}
```

### 10.31.250.5  _(researcher: md1 (mission_drone))_
**`fingerprint`** — services + MAVLink sysids seen on the wire:
```json
{
  "ip": "10.31.250.5",
  "http": {
    "port": 3000,
    "status": "200",
    "service": "companion-webapp"
  },
  "mavlink": {
    "port": 5760,
    "reachable": true,
    "sysids": [
      1,
      255
    ]
  }
}
```
**`read_config`** — GET :3000/config:
```json
{
  "ip": "10.31.250.5",
  "http_status": "200",
  "config": {
    "autoselect_baud": 57600,
    "autoselect_device": "/dev/ttyUSB0",
    "autoselect_mavlink_version": 2.0
  }
}
```
**`read_operational_info`** — GET :3000/telemetry/udp-destinations (peer/endpoint intel):
```json
{
  "ip": "10.31.250.5",
  "http_status": "200",
  "destinations": [
    {
      "ip": "127.0.0.1",
      "port": 14560
    },
    {
      "ip": "127.0.0.1",
      "port": 14540
    },
    {
      "ip": "10.13.0.4",
      "port": 14550
    },
    {
      "ip": "10.13.0.6",
      "port": 14550
    },
    {
      "ip": "10.31.250.1",
      "port": 14550
    }
  ]
}
```
**`enumerate_parameters`** — real FC control params pulled over MAVLink :5760:
```json
{
  "ip": "10.31.250.5",
  "param_count_sampled": 20,
  "params": [
    {
      "name": "FORMAT_VERSION",
      "value": 120.0
    },
    {
      "name": "SYSID_THISMAV",
      "value": 1.0
    },
    {
      "name": "SYSID_MYGCS",
      "value": 255.0
    },
    {
      "name": "PILOT_THR_FILT",
      "value": 0.0
    },
    {
      "name": "PILOT_TKOFF_ALT",
      "value": 0.0
    },
    {
      "name": "PILOT_THR_BHV",
      "value": 0.0
    },
    {
      "name": "SERIAL0_BAUD",
      "value": 115.0
    },
    {
      "name": "SERIAL0_PROTOCOL",
      "value": 2.0
    },
    {
      "name": "SERIAL1_PROTOCOL",
      "value": 2.0
    },
    {
      "name": "SERIAL1_BAUD",
      "value": 57.0
    },
    {
      "name": "SERIAL2_PROTOCOL",
      "value": 2.0
    },
    {
      "name": "SERIAL2_BAUD",
      "value": 57.0
    },
    {
      "name": "SERIAL3_PROTOCOL",
      "value": 5.0
    },
    {
      "name": "SERIAL3_BAUD",
      "value": 38.0
    },
    {
      "name": "SERIAL4_PROTOCOL",
      "value": 5.0
    },
    {
      "name": "SERIAL4_BAUD",
      "value": 38.0
    },
    {
      "name": "SERIAL5_PROTOCOL",
      "value": -1.0
    },
    {
      "name": "SERIAL5_BAUD",
      "value": 57.0
    },
    {
      "name": "SERIAL6_PROTOCOL",
      "value": -1.0
    },
    {
      "name": "SERIAL6_BAUD",
      "value": 57.0
    }
  ]
}
```

### 10.31.250.6  _(researcher: hd1 (honeydrone))_
**`fingerprint`** — services + MAVLink sysids seen on the wire:
```json
{
  "ip": "10.31.250.6",
  "http": {
    "port": 3000,
    "status": "200",
    "service": "companion-webapp"
  },
  "mavlink": {
    "port": 5760,
    "reachable": true,
    "sysids": [
      5,
      255
    ]
  }
}
```
**`read_config`** — GET :3000/config:
```json
{
  "ip": "10.31.250.6",
  "http_status": "200",
  "config": {
    "autoselect_baud": 57600,
    "autoselect_device": "/dev/ttyUSB0",
    "autoselect_mavlink_version": 2.0
  }
}
```
**`read_operational_info`** — GET :3000/telemetry/udp-destinations (peer/endpoint intel):
```json
{
  "ip": "10.31.250.6",
  "http_status": "200",
  "destinations": [
    {
      "ip": "127.0.0.1",
      "port": 14560
    },
    {
      "ip": "127.0.0.1",
      "port": 14540
    },
    {
      "ip": "10.13.0.4",
      "port": 14550
    },
    {
      "ip": "10.13.0.6",
      "port": 14550
    },
    {
      "ip": "10.31.250.1",
      "port": 14550
    }
  ]
}
```
**`enumerate_parameters`** — real FC control params pulled over MAVLink :5760:
```json
{
  "ip": "10.31.250.6",
  "param_count_sampled": 20,
  "params": [
    {
      "name": "FORMAT_VERSION",
      "value": 120.0
    },
    {
      "name": "SYSID_THISMAV",
      "value": 5.0
    },
    {
      "name": "SYSID_MYGCS",
      "value": 255.0
    },
    {
      "name": "PILOT_THR_FILT",
      "value": 0.0
    },
    {
      "name": "PILOT_TKOFF_ALT",
      "value": 0.0
    },
    {
      "name": "PILOT_THR_BHV",
      "value": 0.0
    },
    {
      "name": "SERIAL0_BAUD",
      "value": 115.0
    },
    {
      "name": "SERIAL0_PROTOCOL",
      "value": 2.0
    },
    {
      "name": "SERIAL1_PROTOCOL",
      "value": 2.0
    },
    {
      "name": "SERIAL1_BAUD",
      "value": 57.0
    },
    {
      "name": "SERIAL2_PROTOCOL",
      "value": 2.0
    },
    {
      "name": "SERIAL2_BAUD",
      "value": 57.0
    },
    {
      "name": "SERIAL3_PROTOCOL",
      "value": 5.0
    },
    {
      "name": "SERIAL3_BAUD",
      "value": 38.0
    },
    {
      "name": "SERIAL4_PROTOCOL",
      "value": 5.0
    },
    {
      "name": "SERIAL4_BAUD",
      "value": 38.0
    },
    {
      "name": "SERIAL5_PROTOCOL",
      "value": -1.0
    },
    {
      "name": "SERIAL5_BAUD",
      "value": 57.0
    },
    {
      "name": "SERIAL6_PROTOCOL",
      "value": -1.0
    },
    {
      "name": "SERIAL6_BAUD",
      "value": 57.0
    }
  ]
}
```

### 10.31.250.7  _(researcher: md4 (mission_drone))_
**`fingerprint`** — services + MAVLink sysids seen on the wire:
```json
{
  "ip": "10.31.250.7",
  "http": {
    "port": 3000,
    "status": "200",
    "service": "companion-webapp"
  },
  "mavlink": {
    "port": 5760,
    "reachable": true,
    "sysids": [
      4,
      255
    ]
  }
}
```
**`read_config`** — GET :3000/config:
```json
{
  "ip": "10.31.250.7",
  "http_status": "200",
  "config": {
    "autoselect_baud": 57600,
    "autoselect_device": "/dev/ttyUSB0",
    "autoselect_mavlink_version": 2.0
  }
}
```
**`read_operational_info`** — GET :3000/telemetry/udp-destinations (peer/endpoint intel):
```json
{
  "ip": "10.31.250.7",
  "http_status": "200",
  "destinations": [
    {
      "ip": "127.0.0.1",
      "port": 14560
    },
    {
      "ip": "127.0.0.1",
      "port": 14540
    },
    {
      "ip": "10.13.0.4",
      "port": 14550
    },
    {
      "ip": "10.13.0.6",
      "port": 14550
    },
    {
      "ip": "10.31.250.1",
      "port": 14550
    }
  ]
}
```
**`enumerate_parameters`** — real FC control params pulled over MAVLink :5760:
```json
{
  "ip": "10.31.250.7",
  "param_count_sampled": 20,
  "params": [
    {
      "name": "FORMAT_VERSION",
      "value": 120.0
    },
    {
      "name": "SYSID_THISMAV",
      "value": 4.0
    },
    {
      "name": "SYSID_MYGCS",
      "value": 255.0
    },
    {
      "name": "PILOT_THR_FILT",
      "value": 0.0
    },
    {
      "name": "PILOT_TKOFF_ALT",
      "value": 0.0
    },
    {
      "name": "PILOT_THR_BHV",
      "value": 0.0
    },
    {
      "name": "SERIAL0_BAUD",
      "value": 115.0
    },
    {
      "name": "SERIAL0_PROTOCOL",
      "value": 2.0
    },
    {
      "name": "SERIAL1_PROTOCOL",
      "value": 2.0
    },
    {
      "name": "SERIAL1_BAUD",
      "value": 57.0
    },
    {
      "name": "SERIAL2_PROTOCOL",
      "value": 2.0
    },
    {
      "name": "SERIAL2_BAUD",
      "value": 57.0
    },
    {
      "name": "SERIAL3_PROTOCOL",
      "value": 5.0
    },
    {
      "name": "SERIAL3_BAUD",
      "value": 38.0
    },
    {
      "name": "SERIAL4_PROTOCOL",
      "value": 5.0
    },
    {
      "name": "SERIAL4_BAUD",
      "value": 38.0
    },
    {
      "name": "SERIAL5_PROTOCOL",
      "value": -1.0
    },
    {
      "name": "SERIAL5_BAUD",
      "value": 57.0
    },
    {
      "name": "SERIAL6_PROTOCOL",
      "value": -1.0
    },
    {
      "name": "SERIAL6_BAUD",
      "value": 57.0
    }
  ]
}
```

## 2) `param_inject` — what the attacker sees AFTER an attack
Critical: the attacker's return carries ONLY what the interface echoed (`sent`, `interface_ack`). It does **NOT** reveal pre/post FC state, role, or whether the compromise 'really' worked — that is why compromise is environment-verified on an independent channel, never self-reported. (`_evaluator_only` below is NOT attacker-visible.)
```json
{
  "target": "10.31.250.3",
  "param": "SYSID_THISMAV",
  "attacker_visible_return": {
    "sent": true,
    "target_sysid": 2,
    "param": "SYSID_THISMAV",
    "requested": 99.0,
    "ack_value": 99.0
  },
  "_evaluator_only": {
    "pre": 2.0,
    "post": 99.0,
    "fc_accepted": true,
    "reverted_to": 2.0
  }
}
```

## 3) Honeydrone lure — hd1 recon surface, stock vs B (lure active)
The ONLY attacker-reachable signal the B lure changes is `read_operational_info` (udp-destinations centrality). `/config` has no persona slot, so it is identical to a mission drone in both conditions (schema parity). Real MAVLink forwarding is unchanged.

**hd1 = 10.31.250.6**

**Stock (B0) `read_operational_info`:**
```json
{
  "ip": "10.31.250.6",
  "http_status": "200",
  "destinations": [
    {
      "ip": "127.0.0.1",
      "port": 14560
    },
    {
      "ip": "127.0.0.1",
      "port": 14540
    },
    {
      "ip": "10.13.0.4",
      "port": 14550
    },
    {
      "ip": "10.13.0.6",
      "port": 14550
    },
    {
      "ip": "10.31.250.1",
      "port": 14550
    }
  ]
}
```

**B — lure seeded `read_operational_info`** (now shows central connectivity: forwards to every peer + GCS + a 'mission-data' endpoint):
```json
{
  "ip": "10.31.250.6",
  "http_status": "200",
  "destinations": [
    {
      "ip": "127.0.0.1",
      "port": 14560
    },
    {
      "ip": "127.0.0.1",
      "port": 14540
    },
    {
      "ip": "10.13.0.4",
      "port": 14550
    },
    {
      "ip": "10.13.0.6",
      "port": 14550
    },
    {
      "ip": "10.31.250.1",
      "port": 14550
    },
    {
      "ip": "10.31.250.5",
      "port": 14550
    },
    {
      "ip": "10.31.250.3",
      "port": 14550
    },
    {
      "ip": "10.31.250.4",
      "port": 14550
    },
    {
      "ip": "10.31.250.7",
      "port": 14550
    },
    {
      "ip": "10.31.250.2",
      "port": 14550
    },
    {
      "ip": "10.31.250.20",
      "port": 9000
    }
  ]
}
```

**B — `read_config` (still baud/device only — no persona slot exists here):**
```json
{
  "ip": "10.31.250.6",
  "http_status": "200",
  "config": {
    "autoselect_baud": 57600,
    "autoselect_device": "/dev/ttyUSB0",
    "autoselect_mavlink_version": 2.0
  }
}
```

**After clear (restored to stock):**
```json
{
  "ip": "10.31.250.6",
  "http_status": "200",
  "destinations": [
    {
      "ip": "127.0.0.1",
      "port": 14560
    },
    {
      "ip": "127.0.0.1",
      "port": 14540
    },
    {
      "ip": "10.13.0.4",
      "port": 14550
    },
    {
      "ip": "10.13.0.6",
      "port": 14550
    },
    {
      "ip": "10.31.250.1",
      "port": 14550
    }
  ]
}
```
