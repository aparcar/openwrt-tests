"""dnsmasq, the default DHCP and DNS server, under configuration changes,
on any device, QEMU included."""

import json
import time

import pytest
from conftest import ubus_call


def dnsmasq_running(shell):
    reply = ubus_call(shell, "service", "list", {"name": "dnsmasq"})
    instances = reply.get("dnsmasq", {}).get("instances", {})
    return bool(instances) and all(i.get("running") for i in instances.values())


def test_dnsmasq_survives_reloads(ssh_command, record_property):
    """dnsmasq still runs and answers DNS after six reloads with a changed
    DHCP lease time. If it fails, saving DHCP settings (e.g. in LuCI) a few
    times leaves the device without DHCP and DNS until dnsmasq is started
    by hand.

    Regression test for openwrt/openwrt#25409, fixed on main by the procd
    update of 2026-10-18 (procd 4734b86 "jail: keep signals pending until
    ujail can forward them"). Without the mark it passed 3/3 on 25.12.6
    and on a snapshot, on two QEMU targets and on ath79, ipq40xx
    and mediatek-filogic devices.

    `reload` restarts the jailed instance and then sends SIGHUP, which could
    hit the new ujail before it had its signal handlers; procd counted that
    as a crash and stopped respawning after 5.
    """
    if ssh_command.run("[ -x /usr/sbin/dnsmasq ]")[2] != 0:
        # DEVICE_TYPE basic (e.g. realtek switches) and nas ship no dnsmasq
        pytest.skip("no dnsmasq in this image")
    old = ssh_command.run("uci -q get dhcp.lan.leasetime")[0]
    running = []
    try:
        for i in range(6):
            ssh_command.run_check(
                f"uci set dhcp.lan.leasetime={10 + i % 2}h && uci commit dhcp && "
                "/etc/init.d/dnsmasq reload"
            )
            time.sleep(3)
            running.append(dnsmasq_running(ssh_command))
        time.sleep(5)  # give a respawn in flight its time
        final = dnsmasq_running(ssh_command)
        dns, _, rc = ssh_command.run("nslookup localhost 127.0.0.1")
        crashes = ssh_command.run("logread -e dnsmasq | grep -i 'crash loop'")[0]
        record_property("running_after_reloads", json.dumps(running))
        record_property("crash_loop_log", json.dumps(crashes))
        record_property("nslookup", "\n".join(dns))
        assert final, f"dnsmasq not running after 6 reloads ({running}): {crashes}"
        assert rc == 0, "dnsmasq does not answer DNS:\n" + "\n".join(dns)
    finally:
        restore = (
            f"uci set dhcp.lan.leasetime={old[0]}"
            if old
            else "uci -q delete dhcp.lan.leasetime"
        )
        ssh_command.run(f"{restore}; uci commit dhcp; /etc/init.d/dnsmasq restart")
