# Devices in aparcars Testlab

## Setup

### Coordinator/Exporter

- **Model:** Raspberry Pi 5
- **IP:** `172.20.0.1`
- **Power control:** `pdudaemon` runs on the exporter (`localhost:16421`) and
  toggles PoE on the switches below via its `ubus` driver; each device's
  `PDUDaemonPort.pdu` is the switch (`labgrid-switch-1` to `labgrid-switch-3`)
  and `.index` the port that powers it
  (`labs/labgrid-aparcar/pdudaemon.conf`). The names resolve
  through the exporter's `/etc/hosts` (`labgrid_hosts` in
  `ansible/host_vars/labgrid-aparcar.yml`).

### Management network

`172.20.0.0/24`, untagged on the trunks. It isn't `192.168.128.0/24` (as in
other labs) because DUT VLAN 128 needs `192.168.128.0/24` on the exporter.

| Address      | Device                                  |
| ------------ | --------------------------------------- |
| `172.20.0.1` | Exporter                                |
| `172.20.0.2` | `labgrid-switch-1` (Linksys LGS328MPC)  |
| `172.20.0.3` | labgrid-probe                           |
| `172.20.0.4` | Wi-Fi probe                             |
| `172.20.0.5` | Wi-Fi probe 2                           |
| `172.20.0.6` | `labgrid-switch-2` (Plasma Cloud PSX10) |
| `172.20.0.7` | `labgrid-switch-3` (ZyXEL GS1900-24EP)  |

### Switch 1 (PDU)

- **Model:** Linksys LGS328MPC v2 (PoE, running OpenWrt)
- **IP:** `172.20.0.2`
- **DUT ports:** `lan1`–`lan24`, VLAN 101–124. `lan28` is the uplink of
  switch 3.
- **Rack:** one rack with only the devices on this switch, each in a printed
  10" holder.

### Switch 2 (PDU)

- **Model:** Plasma Cloud PSX10 (PoE, running OpenWrt)
- **IP:** `172.20.0.6`
- **DUT ports:** `lan1`–`lan8`, VLAN 125–132. `lan9`/`lan10` are SFP+.
- **Use:** external devices powered only over PoE (access points and the
  like).

### Switch 3 (PDU)

- **Model:** ZyXEL GS1900-24EP (802.3af PoE on `lan1`–`lan12`, at most
  15.4 W per port, running OpenWrt with the kernel PSE driver; the `poe` ubus
  object comes from rpcd-mod-ethtool-poe, see below)
- **IP:** `172.20.0.7`
- **DUT ports:** `lan1`–`lan23`, VLAN 133–155. `lan24` is the uplink to
  switch 1 `lan28`.

All switches are set up with `contrib/labgrid-switch/install-switch.sh`
(VLANs, trunks, management address, hostname):

```shell
sh contrib/labgrid-switch/install-switch.sh --name labgrid-switch-1 \
    --address 172.20.0.2/24 --gateway 172.20.0.1 \
    --first-vlan 101 --ports 24 --transit 125-155 \
    --trunk lan25 --trunk lan26 --trunk lan27 --trunk lan28 \
    root@172.20.0.2 -J labgrid-aparcar

sh contrib/labgrid-switch/install-switch.sh --name labgrid-switch-2 \
    --address 172.20.0.6/24 --gateway 172.20.0.1 \
    --first-vlan 125 --ports 8 --trunk lan9 \
    root@172.20.0.6 -J labgrid-aparcar

sh contrib/labgrid-switch/install-switch.sh --name labgrid-switch-3 \
    --address 172.20.0.7/24 --gateway 172.20.0.1 \
    --first-vlan 133 --ports 24 --trunk lan24 \
    root@172.20.0.7 -J labgrid-aparcar
```

Switch 1's transit range covers switch 2 (125–132) and switch 3 (133–155):
the script takes one range, and its trunks carry both switches' VLANs to the
exporter and the probe.

It writes the config without applying it; `/etc/init.d/network restart` on
the switch does.

### Power strip (PDU)

- **Model:** Shelly Power Strip 4 Gen4 (`ShellyPStripG4-D885ACEBBCB0`), for
  devices that can't be powered over PoE
- **pdudaemon name:** `labgrid-strip-1`, driver `shelly_gen2`: JSON-RPC over
  HTTP to the strip at `192.168.8.214` (Wi-Fi). The driver connects to the
  PDU's name, so `labgrid_hosts` in the host's `ansible/host_vars` maps
  `labgrid-strip-1` to that address. Bluetooth LE (`shelly_ble`) dropped
  every connection during service discovery (HCI reason 0x3e).
- **Outlets:** `PDUDaemonPort.index` 0–3, so index 3 is the fourth socket.
  Index 3 powers the UniFi Cloud Gateway Fiber (`ubnt_ucgfiber`, bring-up
  only: no published image yet, so its healthcheck fails and CI schedules
  nothing on it). Index 2 powers the ZyXEL GS1900-8HP B1
  (`zyxel_gs1900-8hp-b1`).
  Index 1 powers the WatchGuard Firebox M300 (`watchguard_firebox-m300`).
  Index 0 powers the Linksys LGS352MPC (`linksys_lgs352mpc`, bring-up only:
  OpenWrt supports only the LGS352C; console on the M300's former
  adapter, `xhci-hcd.1` `2.3`, while the M300's connector is broken).
- Authentication must stay disabled on the strip (`shelly_gen2` doesn't
  support it), and it needs a fixed address (DHCP reservation).

### labgrid-probe

- **Model:** GL.iNet GL-MT2500 (`contrib/labgrid-probe`)
- **IP:** `172.20.0.3`
- **labgrid place:** `labgrid-aparcar-probe` (tag `role: probe`). Tests
  reserve and lock it for the test modules that use it.
- Sits on a trunk port with every DUT VLAN tagged. Per DUT it creates one
  network namespace on the LAN VLAN (DHCP client, iperf3 client) and one on
  the WAN VLAN (iperf3 server, DHCP for the DUT's WAN), so
  `tests/test_probe_lan.py` can test DHCP, DNS, SLAAC and LAN→WAN throughput
  through the DUT. Controlled as the `labgrid-probe` ubus object over HTTP;
  see `contrib/labgrid-probe/README.md`.

## Network

Every DUT gets two switch ports, each untagged in its own VLAN:

- **Switch ports:** on switch 1, port `lanN` is the untagged member of VLAN
  `100+N`; on switch 2, of VLAN `124+N`; on switch 3, of VLAN `132+N`.
- **Trunks:**
  - Switch 1 `lan25` and `lan26` carry all DUT VLANs (101–155) tagged, plus
    the management network (VLAN 1) untagged. That's where the exporter and
    the labgrid-probe are connected.
  - Switch 1 `lan28` is the uplink of switch 3 (its `lan24`): the DUT VLANs
    tagged, management untagged. Switch 2 isn't connected at the moment.
  - Switch 1 `lan27` is a trunk as well (all DUT VLANs tagged, management
    untagged).
- **LAN VLAN** (the DUT's LAN port):
  - The exporter has `192.168.<VLAN>.1/24` for TFTP and `192.168.1.<VLAN>/24`
    to reach the DUT, which keeps its default `192.168.1.1`.
  - U-Boot gets static addresses: `serverip` is `192.168.<VLAN>.1` and
    `ipaddr` is `.2`, set by the strategy from the `tftp://` URL. It never
    needs DHCP.
  - Once booted, the DUT is the only DHCP server on this segment: the
    exporter's dnsmasq serves TFTP only, no DHCP.
- **WAN VLAN** (the DUT's WAN port, if cabled): the exporter is the upstream
  (`192.168.<VLAN>.1`, IP forwarding). The DUT's WAN lease comes from the
  labgrid-probe while a test has the WAN side up (`wan_up`; range
  `.100`–`.200`, router `.1`); the exporter serves no DHCP. It's
  declared per place as a `wan` resource in `exporter.yaml`:

  ```yaml
  wan:
    cls: NetworkInterface
    ifname: vlan101
  ```

  Tests read it as the place's `RemoteNetworkInterface` named `wan`.

## Wiring

### Network and power

Switch 1 port `lanN` is VLAN `100+N`, switch 2 port `lanN` is VLAN `124+N`,
switch 3 port `lanN` is VLAN `132+N`.
⚡ marks the PoE port that pdudaemon toggles (`PDUDaemonPort.index`, on the
switch named in `PDUDaemonPort.pdu`). Devices still moving in the
restructure (see "Moving" below) are left out.

```mermaid
flowchart LR
  EXP["Exporter (Raspberry Pi 5)<br/>172.20.0.1<br/>pdudaemon :16421 · TFTP"]
  PROBE["labgrid-probe (GL-MT2500)<br/>172.20.0.3"]
  SW3["ZyXEL GS1900-24EP (PoE, OpenWrt) · 172.20.0.7<br/>lan1–lan23: VLAN 133–155"]

  subgraph SW["Linksys LGS328MPC v2 (PoE, OpenWrt) · 172.20.0.2"]
    T["lan25 / lan26<br/>trunk: VLAN 101–155 tagged<br/>+ mgmt untagged"]
    U["lan28<br/>trunk: VLAN 101–155 tagged<br/>+ mgmt untagged"]
  end

  EXP ---|trunk| T
  PROBE ---|trunk| T
  SW3 ---|lan24| U

  SW ---|"lan1 LAN ⚡"| d1["Raspberry Pi 3B"]
  SW ---|"lan2 LAN ⚡"| d2["Raspberry Pi 4"]
  SW ---|"lan3 WAN ⚡ · lan4 LAN"| d3["ASUS RT-N14U"]
  SW ---|"lan5 WAN ⚡ · lan6 LAN"| d4["Genexis Pulse EX400"]
  SW ---|"lan7 LAN ⚡ · lan8 WAN"| d5["UniFi Security Gateway"]
  SW ---|"lan9 WAN ⚡ · lan10 LAN"| d6["8devices Mango-DVK"]
  SW ---|"lan11 WAN ⚡ · lan12 LAN"| d7["8devices Habanero DVK"]
  SW ---|"lan13 WAN ⚡ · lan14 LAN"| d8["BPi-R4"]
  SW ---|"lan15 LAN ⚡"| d9["RIPE Atlas v5"]
  SW ---|"lan16 LAN ⚡ (splitter)"| d10["WD My Book Live"]
  SW ---|"lan17 WAN ⚡ · lan18 LAN"| d11["BPi-R4-Lite"]
  SW ---|"lan19 LAN · lan20 WAN ⚡"| d12["OpenWrt One"]
  SW ---|"lan21 WAN ⚡ · lan22 LAN"| d13["BPi-R64"]
  SW ---|"lan23 LAN ⚡"| d14["Raspberry Pi 5"]
  SW ---|"lan24 LAN ⚡ (5 V splitter)"| d23["BeagleBone Black"]
  SW3 ---|"lan3 WAN ⚡ · lan4 LAN"| d15["Aruba AP-32x"]
  SW3 ---|"lan5 WAN ⚡ (splitter) · lan6 LAN"| d24["TP-Link TL-WDR3600 v1"]
  SW3 ---|"lan7 WAN · lan8 LAN ⚡"| d16["ASUS RT-N16"]
  SW3 ---|"lan1 LAN ⚡"| d17["IgniteNet SS-W2-AC2600"]
  SW3 ---|"lan2 LAN ⚡"| d19["Enterasys WS-AP3710i"]
  SW3 ---|"lan13 WAN · lan14 LAN (strip 3)"| d20["UniFi Cloud Gateway Fiber"]
  SW3 ---|"lan15 WAN · lan16 LAN (strip 1)"| d22["WatchGuard Firebox M300"]
  SW3 ---|"lan17 LAN · lan18 its lan2 (strip 2)"| d21["ZyXEL GS1900-8HP B1"]
  SW3 ---|"lan19 LAN (strip 0)"| d25["Linksys LGS352MPC"]
```

### USB (serial consoles and SD-Muxes)

Four hubs (hub layout from `lsusb -t` on 2026-12-05, ports from
`labgrid-suggest` after the recabling on 2026-12-08; bus 1 is `xhci-hcd.0`,
bus 3 is `xhci-hcd.1`). The labels are the `ID_PATH` port numbers.

- `xhci-hcd.0` `1` and `2`: 4-port hubs, each with a second 4-port hub on
  its port 1.
- `xhci-hcd.1` `1`: a 4-port hub with a second 4-port hub on its port 1.
- `xhci-hcd.1` `2`: a 7-port hub with a 4-port hub on its port 1.

Most consoles are CH340-family adapters: `ch341` (`ttyUSB`, matched with
`@port_number: 0`) or CH343/CH9102 `cdc_acm` (`ttyACM`). The OpenWrt One
and the BPi-R4-Lite have their own LGT8F328P `cdc_acm` console (with an HID
interface), the USG a PL2303. The CH343/CH9102 adapters are matched by
their `ID_SERIAL_SHORT`, so they can move to another port; the others have
no unique serial (`ch341`, PL2303, the LGT8F328P's `0000`) and stay on
their `ID_PATH`.

```mermaid
flowchart LR
  subgraph EXP["Exporter (Raspberry Pi 5)"]
    X0["xhci-hcd.0<br/>bus 1 USB2"]
    X1["xhci-hcd.1<br/>bus 3 USB2"]
  end

  X0 -->|"1.1.1"| a1["Genexis Pulse EX400"]
  X0 -->|"1.1.2"| a2["Raspberry Pi 4"]
  X0 -->|"1.1.3.1"| m3["USB-SD-Mux<br/>Raspberry Pi 4 SD"]
  X0 -->|"1.1.4"| a4["ASUS RT-N14U"]
  X0 -->|"1.2"| a5["Raspberry Pi 3B"]
  X0 -->|"1.3.1"| m1["USB-SD-Mux<br/>Raspberry Pi 3B SD"]
  X0 -->|"1.4"| p1["iPhone probe"]
  X0 -->|"2.1.2"| c2["RIPE Atlas v5"]
  X0 -->|"2.1.3"| c3["BPi-R4"]
  X0 -->|"2.1.4"| c4["WD My Book Live"]
  X0 -->|"2.2"| c5["BPi-R4-Lite"]
  X0 -->|"2.3"| c6["OpenWrt One"]
  X0 -->|"2.4"| c7["BPi-R64"]

  X1 -->|"1.1.1"| b1["BeagleBone Black"]
  X1 -->|"1.1.2"| b2["8devices Mango-DVK"]
  X1 -->|"1.1.3"| b3["8devices Habanero DVK"]
  X1 -->|"1.1.4.1"| m2["USB-SD-Mux FAST<br/>Raspberry Pi 5 SD"]
  X1 -->|"1.2"| b4["Raspberry Pi 5<br/>(debug UART)"]
  X1 -->|"1.3"| b5["UniFi Security Gateway"]
  X1 -->|"2.1.1"| d1["IgniteNet SS-W2-AC2600"]
  X1 -->|"2.1.3"| d2["Enterasys WS-AP3710i"]
  X1 -->|"2.1.4"| d3["Aruba AP-32x"]
  X1 -->|"2.2"| d4["ZyXEL GS1900-8HP B1"]
  X1 -->|"2.3"| d5["Linksys LGS352MPC<br/>(was M300's)"]
  X1 -->|"2.4"| d6["TP-Link TL-WDR3600 v1"]

  classDef mux fill:#eef,stroke:#669
  class m1,m2,m3 mux
```

Free: `xhci-hcd.0` `2.1.1`, `xhci-hcd.1` `1.4`, `2.1.2`, `2.5`–`2.7`. The
UniFi Cloud Gateway Fiber has no console attached. The Android probe was on
`xhci-hcd.0` `2.4` (now the BPi-R64); its new port isn't recorded.

The USB-SD-Mux shows up as a `0424:2640` hub with a `0424:4041` card reader on
its port 1, which is the `USBSDMuxDevice` `ID_PATH` (e.g. `…:1.3.1`).
The Raspberry Pi 5 needs the FAST SD-Mux: with a rev4.0 it got read errors
at its SDR104 card speed. The Pi 3B and 4 (at most 50 MHz) use rev4.0 ones.

## Devices

Derived from `labs/labgrid-aparcar/exporter.yaml`. Each row is
a labgrid place named `labgrid-aparcar-<device>`. LAN and WAN are
`<VLAN> (<switch port>)`; ⚡ marks the port that powers the device over PoE
(pdudaemon's `PDUDaemonPort.index` is that port's number).

### Switch 1 (`labgrid-switch-1`)

| Device                 | LAN            | WAN            | Serial `ID_PATH`                      | Firmware delivery         |
| ---------------------- | -------------- | -------------- | ------------------------------------- | ------------------------- |
| Raspberry Pi 3B        | 101 (lan1 ⚡)   | –              | `platform-xhci-hcd.0-usb-0:1.2:1.0`   | SD-Mux (`USBSDMuxDevice`) |
| Raspberry Pi 4         | 102 (lan2 ⚡)   | –              | `platform-xhci-hcd.0-usb-0:1.1.2:1.0` | SD-Mux (`USBSDMuxDevice`) |
| ASUS RT-N14U           | 104 (lan4)     | 103 (lan3 ⚡)   | `platform-xhci-hcd.0-usb-0:1.1.4:1.0` | TFTP via `192.168.104.1`  |
| Genexis Pulse EX400    | 106 (lan6)     | 105 (lan5 ⚡)   | `platform-xhci-hcd.0-usb-0:1.1.1:1.0` | TFTP via `192.168.106.1`  |
| UniFi Security Gateway | 107 (lan7 ⚡)   | 108 (lan8)     | `platform-xhci-hcd.1-usb-0:1.3:1.0`   | TFTP via `192.168.107.1`  |
| 8devices Mango-DVK     | 110 (lan10)    | 109 (lan9 ⚡)   | `platform-xhci-hcd.1-usb-0:1.1.2:1.0` | TFTP via `192.168.110.1`  |
| 8devices Habanero DVK  | 112 (lan12)    | 111 (lan11 ⚡)  | `platform-xhci-hcd.1-usb-0:1.1.3:1.0` | TFTP via `192.168.112.1`  |
| BananaPi BPi-R4        | 114 (lan14)    | 113 (lan13 ⚡)  | `platform-xhci-hcd.0-usb-0:2.1.3:1.0` | TFTP via `192.168.114.1`  |
| RIPE Atlas v5          | 115 (lan15 ⚡)  | –              | `platform-xhci-hcd.0-usb-0:2.1.2:1.0` | TFTP via `192.168.115.1`  |
| WD My Book Live        | 116 (lan16 ⚡)  | –              | `platform-xhci-hcd.0-usb-0:2.1.4:1.0` | TFTP via `192.168.116.1`  |
| BananaPi BPi-R4-Lite   | 118 (lan18)    | 117 (lan17 ⚡)  | `platform-xhci-hcd.0-usb-0:2.2:1.0`   | TFTP via `192.168.118.1`  |
| OpenWrt One            | 119 (lan19)    | 120 (lan20 ⚡)  | `platform-xhci-hcd.0-usb-0:2.3:1.0`   | TFTP via `192.168.119.1`  |
| BananaPi BPi-R64       | 122 (lan22)    | 121 (lan21 ⚡)  | `platform-xhci-hcd.0-usb-0:2.4:1.0`   | TFTP via `192.168.122.1`  |
| Raspberry Pi 5         | 123 (lan23 ⚡)  | –              | `platform-xhci-hcd.1-usb-0:1.2:1.0`   | SD-Mux (`USBSDMuxDevice`) |
| BeagleBone Black       | 124 (lan24 ⚡)  | –              | `platform-xhci-hcd.1-usb-0:1.1.1:1.0` | TFTP via `192.168.124.1`  |

No free ports. The WD My Book Live is powered through a 12 V PoE splitter.
The BeagleBone Black is in `maintenance:` for bring-up: release images
need an SD-Mux (not attached yet), the initramfs for TFTP boot isn't in
OpenWrt yet.

#### Moving

Disabled (commented out in `devices:` of `lab.yaml`) until they get new
ports and consoles; their entries in `exporter.yaml` still hold the old
values: o2 Box 6431, StarFive VisionFive2 and Plasma Cloud PA2200 (its
lan15 and console went to the RIPE Atlas).

### Switch 3 (`labgrid-switch-3`)

| Device                | LAN            | WAN          | Serial `ID_PATH`                        | Firmware delivery                  |
| --------------------- | -------------- | ------------ | --------------------------------------- | ---------------------------------- |
| IgniteNet SS-W2-AC2600 | 133 (lan1 ⚡)  | –            | `platform-xhci-hcd.1-usb-0:2.1.1:1.0`   | TFTP via `192.168.133.1`           |
| Enterasys WS-AP3710i  | 134 (lan2 ⚡)   | –            | `platform-xhci-hcd.1-usb-0:2.1.3:1.0`   | TFTP via `192.168.134.1`           |
| Aruba AP-32x          | 136 (lan4)     | 135 (lan3 ⚡) | `platform-xhci-hcd.1-usb-0:2.1.4:1.0`   | TFTP via `192.168.135.1` (WAN)     |
| TP-Link TL-WDR3600 v1 | 138 (lan6)     | 137 (lan5 ⚡) | `platform-xhci-hcd.1-usb-0:2.4:1.0`     | TFTP via `192.168.138.1`           |
| ASUS RT-N16           | 140 (lan8 ⚡)   | 139 (lan7)   | `platform-xhci-hcd.0-usb-0:1.4.3:1.0`   | CFE flashes via `192.168.140.1`    |
| UniFi Cloud Gateway Fiber | 146 (lan14) | 145 (lan13) | – (not attached)                        | TFTP via `192.168.146.1`           |
| WatchGuard Firebox M300 | 148 (lan16) | 147 (lan15) | none (went to the LGS352MPC)          | TFTP via `192.168.148.1`           |
| ZyXEL GS1900-8HP B1   | 149 (lan17), its lan2: 150 (lan18) | – | `platform-xhci-hcd.1-usb-0:2.2:1.0`     | TFTP via `192.168.149.1`           |
| Linksys LGS352MPC     | 151 (lan19)    | –            | `platform-xhci-hcd.1-usb-0:2.3:1.0`     | TFTP via `192.168.151.1`           |

The RT-N16 isn't in `devices:`, and its console's hub
(hub D on `xhci-hcd.0` `1.4`) is no longer attached. `lan1`'s PoE output was
broken earlier (it classified a powered device but never switched power on);
on 2026-12-05 it delivered power to the IgniteNet (class 4).

PoE: the 24EP's PoE controller is a Gen1 MCU (Broadcom dialect, firmware
v16.1) with two BCM59011 PSE chips (id `0xe011`). Switch 3 runs a self-built
image with the in-kernel realtek-pse-mcu driver (it needs the BCM59011 id,
not in OpenWrt yet) and rpcd-mod-ethtool-poe for the `poe` ubus object, so
pdudaemon's `ubus` driver works unchanged. A stock OpenWrt image brings back
realtek-poe, and sysupgrade drops `/usr/share/rpcd/acl.d/pdudaemon.json`:
run `install-switch.sh` again after flashing one. The PSE inputs are in port
order (`lanN` is PSE port N-1); `ethtool --show-pse lanN` shows a port's
state, `ethtool --set-pse lanN c33-pse-admin-control enable|disable` or
`ubus call poe manage '{"port":"lanN","enable":true}'` switches it. The
budget is 130 W, at most 15.4 W per port (802.3af). The PoE controller keeps
each port's on/off state across a reboot of the switch.

### Switch 2 (`labgrid-switch-2`)

No devices: switch 2 is being turned into the switch for external,
PoE-only devices (access points and the like).

Notes:

- **Firmware delivery:**
  - TFTP devices are flashed from the exporter's `/srv/tftp/<device>/`. Their
    `TFTPProvider.external` is a `tftp://192.168.<VLAN>.1/<device>/` URL.
  - The UniFi Security Gateway's U-Boot fetches over LAN 1 (octeth1), not
    its WAN port.
  - The Raspberry Pis have no TFTP provider: they are
    imaged by switching their SD card to the host via a `USBSDMuxDevice`.
  - The ASUS RT-N16 has CFE instead of U-Boot and no netbootable image:
    `CFETFTPStrategy` interrupts CFE, gives it `192.168.140.2` and writes the
    TRX to flash over TFTP on every run (several minutes).
  - The o2 Box 6431's U-Boot (2013.10-openwrt4) has no `echo`
    (`SmallUBootDriver`); it loads the initramfs to `0x82000000` and boots it
    from RAM.
- **WAN VLAN:** "–" means the board has no WAN port, or it isn't cabled. The
  WAN VLANs were identified from the WAN MAC (LAN MAC ±1) in the exporter's
  DHCP leases.
- **Serial:** the Raspberry Pi 5's console is on its 3-pin debug UART
  connector (`serial0` there; GPIO 14/15 are off in the stock image). The
  Raspberry Pi 5, Enterasys, UniFi Security Gateway, IgniteNet, Aruba
  AP-32x, o2 Box 6431, ASUS RT-N16 and Firebox M300
  additionally match `@port_number: 0`.
- **GS1900-8HP B1:** the loop cables lan5↔lan6 and lan7↔lan8 for the
  kernel's DSA selftests are detached, so official images run on it. With
  the loops plugged in it must go back into `maintenance:`: an official
  image would bridge them; only self-built kselftest images keep lan5–8 out
  of the bridge. Its stock U-Boot enables all ports with `rtk network on`,
  so the target file stops RX/TX on lan5–8 there (`mw.l` on
  `MAC_PORT_CTRL`, not saved) before TFTP. All consoles run at the default 115200
  baud, except the ASUS RT-N14U (57600, `speed` in its `USBSerialPort`).
- **LAN access:** the `NetworkService` reaches each device at
  `192.168.1.1%vlan<LAN VLAN>` as `root`.
- The devices the lab offers (its places' `device=` tags) come from the
  `devices:` list in `labs/labgrid-aparcar/lab.yaml`, not from this file.

## Status (2026-12-04)

Switch 1 was rebuilt as one rack (see the table above). In `maintenance:`
of `lab.yaml` (CI skips them):

- **o2 Box 6431:** unstable on its PoE splitter power (random LZMA unpack
  failures in U-Boot, oopses, garbled UART input, TFTP frame errors); next
  step is its original power supply.

The 8devices Mango-DVK boots and passes `test_base.py` except
`test_kernel_errors`: OpenWrt's UBI auto-attach tries its NOR partition
named `data`, which isn't UBI (`UBI error: no valid UBI magic found inside
mtd11`, harmless).

Gone: the Pine64 Rock64 (switch 3's 802.3af ports couldn't power it).
