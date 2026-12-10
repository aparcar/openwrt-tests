# Known upstream issues

Tests that reproduce open OpenWrt issues. Each is marked `xfail` (not
strict) with the issue in its reason: while the bug exists the result is
XFAIL, once it's fixed it turns XPASS, which is the signal to drop the mark.
For now every `test_known_issues_*.py` test is expected to fail on every
device, setup included: on a device without the bug it shows XPASS.
`test_reboot` and `test_poweroff` are skipped.

| Test | Issue | Where | What fails |
|---|---|---|---|
| `test_known_issues_userspace.py::test_dnsmasq_dhcp_range_without_dhcpv4` | [openwrt#25067](https://github.com/openwrt/openwrt/issues/25067) | any device, QEMU | a `config dhcp` section without `dhcpv4 'server'` silently gets no `dhcp-range` |
| `test_known_issues_userspace.py::test_firewall_stop_keeps_foreign_tables` | [openwrt#11620](https://github.com/openwrt/openwrt/issues/11620) | firewall4 images, QEMU | `service firewall stop` runs `fw4 flush` and deletes other packages' nft tables |
| `test_known_issues_userspace.py::test_wireguard_hex_mtu_and_port_name` | [openwrt#26538](https://github.com/openwrt/openwrt/issues/26538) | main (ucode wireguard handler) | a hex `mtu` (0x578) and a service-name `listen_port` (openvpn) are not applied |
| `test_known_issues_userspace.py::test_map_t_applies_mtu` | [openwrt#25192](https://github.com/openwrt/openwrt/issues/25192) | any device, QEMU (installs `map`, `kmod-nat46`) | a MAP-T interface ignores `option mtu`: the nat46 device keeps mtu 16384 |
| `test_known_issues_userspace.py::test_procd_stop_between_fork_and_exec` | [openwrt#26003](https://github.com/openwrt/openwrt/issues/26003) | 25.12.x, 24.10.x (xfail only there; a plain test on snapshot) | a service stopped between fork and exec runs procd's SIGTERM handler ("procd: - shutdown -"), execs anyway and is SIGKILLed 5 s later |
| `test_known_issues_userspace.py::test_fw4_render_with_few_fds`, `test_rpcd_reload_keeps_fds` | [openwrt#24598](https://github.com/openwrt/openwrt/issues/24598) | 25.12.0 to 25.12.6 only (fixed on main and openwrt-25.12) | ucode keeps every `include()`d file open: fw4 needs ~64 fds for the default ruleset (EMFILE on large configs), rpcd leaks ~4 fds per reload; drop the xfail once 25.12.7 is the stable release |
| `test_known_issues_userspace.py::test_procd_seccomp_without_jail` | [procd#75](https://github.com/openwrt/procd/pull/75) (pull request) | images with procd-ujail and procd-seccomp, QEMU (installs umdns) | a service with a seccomp filter and `jail 0` (umdns) runs as `ujail -m trace` under /sbin/seccomp-trace, unfiltered (`Seccomp: 0`, ptraced) |
| `test_wifi_hwsim.py::test_wifi_reload_applies_wifi_vlan` | [openwrt#26811](https://github.com/openwrt/openwrt/issues/26811) | QEMU hwsim | `wifi reload` doesn't apply wifi-vlan changes (`bridge_isolate`) |
| `test_wifi_hwsim.py::test_wifi_multi_radio_sta_stays_on_band` | [openwrt#25662](https://github.com/openwrt/openwrt/issues/25662) | QEMU hwsim (multi_radio) | a 2.4 GHz station on a multi-radio wiphy joins its SSID on 5 GHz |
| `test_known_issues_net.py::test_bridge_mac_returns_from_foreign_port` | [openwrt#26131](https://github.com/openwrt/openwrt/issues/26131) (+#24760, #25305) | MT753x DSA: BPi-R4-Lite, BPi-R4, EX400 | a host is unreachable for minutes after its MAC was learned on a non-switch bridge port |
| `test_known_issues_net.py::test_ra_prefix_survives_upstream_reconnect` | [odhcpd#387](https://github.com/openwrt/odhcpd/issues/387) | any probe DUT (simulated upstream) | after an upstream reconnect with `ip6ifaceid random`, the LAN /64 is announced with lifetime 0 |
| `test_known_issues_net.py::test_flowtable_keeps_wifi_after_restart[band]` | [openwrt#25646](https://github.com/openwrt/openwrt/issues/25646) | any device with Wi-Fi | the AP interface is missing from the flowtable after `wifi down/up`; for now the whole test (all bands, setup included) is expected to fail, as some devices' radios don't come up (E8450 5 GHz, MSM460) |
| `test_probe_lan.py::test_lan_soak_no_tx_timeout` | [openwrt#20570](https://github.com/openwrt/openwrt/issues/20570) | rpi-4 | NETDEV WATCHDOG tx timeout during the LAN iperf soak |
| `test_base.py::test_kernel_errors` | not reported yet | 8devices_mango-dvk, main and 25.12 | `UBI error: no valid UBI magic found inside mtd11` on every boot: the UBI auto-attach patch (generic 490-) probes the 1 MiB SPI-NOR `data` partition, which holds no UBI; xfail only while it is the only kernel error |
| `test_known_issues_platform.py::test_poweroff` | [openwrt#18481](https://github.com/openwrt/openwrt/issues/18481) | openwrt_one | the board boots again ~25 s after `poweroff` (EM6324 watchdog) |
| `test_known_issues_platform.py::test_reboot` | [openwrt#26753](https://github.com/openwrt/openwrt/issues/26753) | ignitenet_ss-w2-ac2600, snapshot | `reboot` hangs: no bootloader banner after "Restarting system" |
| `test_known_issues_platform.py::test_qcom_socinfo_debugfs` | [openwrt#17756](https://github.com/openwrt/openwrt/issues/17756) | ipq806x | reading `/sys/kernel/debug/qcom_socinfo/*` oopses |
| `test_kselftest_net.py::test_kselftest_dsa_loops[...]` (bridge_locked_port, bridge_mdb, bridge_mld, bridge_vlan_aware, bridge_vlan_unaware, tc_actions) | not reported yet | zyxel_gs1900-8hp-b1 (rtl83xx DSA) | no FDB isolation: known unicast to a standalone port is forwarded to the bridge port that learned the MAC and dropped, not trapped to the CPU |
| `test_kselftest_net.py::test_kselftest_forwarding[...]` (bridge_igmp, bridge_mld, tc_actions) | – (slow CPU) | zyxel_gs1900-8hp-b1 | 500 MHz CPU: "exclude timeout" fails, tc_actions exceeds 900 s |
| `test_kselftest_net.py::test_kselftest_drivers_net[queues.py]` | – (kernel config) | zyxel_gs1900-8hp-b1 | single-core kernel without RPS has no sysfs `rx-*` queues to compare with |
| `test_kselftest_net.py::test_kselftest_drivers_net[hw/irq.py]` | not reported yet | zyxel_gs1900-8hp-b1 (rtl838x eth) | the driver's NAPIs report no IRQ (no `netif_napi_set_irq()`) |
| – (no session to test in) | [openwrt#25302](https://github.com/openwrt/openwrt/issues/25302) | enterasys_ws-ap3710i, 25.12 | initramfs hangs after "Uncompressing Kernel Image"; healthcheck pinned to 23.05.5 |

Notes:

- `test_reboot` and `test_poweroff` run on every board whose strategy has an
  `off` state (not QEMU, not SD-mux) and power it off afterwards, so the
  next test boots it again. Both are skipped for now: the extra power
  cycles and boots lost labs' consoles and ended whole runs.
- odhcpd#387 uses a static interface on `lo` as a stand-in upstream; move it
  to the debian probe's DHCPv6-PD WAN once that's available, since the
  stand-in may not trigger the bug.
- The dnsmasq, firewall and #26131 tests briefly disrupt DHCP/DNS, the
  firewall or the probe's LAN link (up to ~5 minutes on an affected board).
