"""Known, still-open upstream bugs in OpenWrt's userspace services, reproduced
on any device, QEMU included.

Each test is marked xfail (not strict) with the upstream issue in its
reason: the CI documents the bug while it is open and shows XPASS once
upstream fixes it, which is the cue to drop the mark.
"""

import json
import re
import time

import pytest


def wait_up(shell, iface, timeout=30):
    """True once netifd reports `iface` up."""
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        out, _, rc = shell.run(f"ifstatus {iface}")
        if rc == 0 and json.loads("\n".join(out)).get("up"):
            return True
        time.sleep(2)
    return False


@pytest.mark.xfail(
    reason="openwrt/openwrt#25067: a dhcp section without `dhcpv4 'server'` "
    "silently gets no dhcp-range",
    strict=False,
)
def test_dnsmasq_dhcp_range_without_dhcpv4(ssh_command, record_property):
    """dnsmasq serves DHCP on an interface whose `config dhcp` section has a
    start, limit and lease time but no `dhcpv4` option, as configs written
    before 25.12 do. If it fails, such networks (e.g. a guest network kept
    through an upgrade) silently get no DHCP.

    Known issue: openwrt/openwrt#25067

    The dnsmasq init script now treats a missing `dhcpv4` as `disabled` and
    skips the section without logging anything. Config only: a static
    interface on an empty bridge, then the generated
    /var/etc/dnsmasq.conf.* is checked for its dhcp-range.
    """
    try:
        ssh_command.run_check(
            "uci set network.kitest_br=device && "
            "uci set network.kitest_br.type=bridge && "
            "uci set network.kitest_br.name=br-kitest && "
            "uci set network.kitest_br.bridge_empty=1 && "
            "uci set network.kitest=interface && "
            "uci set network.kitest.device=br-kitest && "
            "uci set network.kitest.proto=static && "
            "uci set network.kitest.ipaddr=192.168.151.1/24 && "
            "uci set dhcp.kitest=dhcp && "
            "uci set dhcp.kitest.interface=kitest && "
            "uci set dhcp.kitest.start=100 && "
            "uci set dhcp.kitest.limit=50 && "
            "uci set dhcp.kitest.leasetime=12h && "
            "uci commit network && uci commit dhcp && reload_config"
        )
        assert wait_up(ssh_command, "kitest"), "interface kitest did not come up"
        ssh_command.run_check("/etc/init.d/dnsmasq restart && sleep 3")
        conf = ssh_command.run("cat /var/etc/dnsmasq.conf.*")[0]
        ranges = [line for line in conf if line.startswith("dhcp-range=")]
        record_property("dhcp_ranges", json.dumps(ranges))
        assert any("192.168.151." in line for line in ranges), (
            f"no dhcp-range for kitest: {ranges}"
        )
    finally:
        ssh_command.run(
            "uci -q delete network.kitest; uci -q delete network.kitest_br; "
            "uci -q delete dhcp.kitest; uci commit network; uci commit dhcp; "
            "reload_config"
        )


@pytest.mark.xfail(
    reason="openwrt/openwrt#11620: `service firewall stop` flushes the whole "
    "nft ruleset, other packages' tables too",
    strict=False,
)
def test_firewall_stop_keeps_foreign_tables(ssh_command, record_property):
    """Stopping the firewall removes only firewall4's own nftables table and
    leaves the tables of other software alone. If it fails, `service firewall
    stop` also wipes the rules of packages like mwan3 or a VPN, and a later
    start does not bring them back.

    Known issue: openwrt/openwrt#11620

    The init script maps `stop` to `fw4 flush`, which flushes the entire
    ruleset; `fw4 stop` would delete only `inet fw4`.
    """
    if ssh_command.run("[ -x /sbin/fw4 ]")[2] != 0:
        pytest.skip("no firewall4 in this image")
    try:
        ssh_command.run_check("nft add table inet kitest")
        ssh_command.run_check("/etc/init.d/firewall stop")
        tables = ssh_command.run_check("nft list tables")
        record_property("tables_after_stop", json.dumps(tables))
        assert "table inet kitest" in tables, f"foreign table flushed: {tables}"
    finally:
        ssh_command.run("/etc/init.d/firewall start")
        ssh_command.run("nft delete table inet kitest")


@pytest.fixture
def wireguard(shell_command):
    """wireguard-tools, installed from the release feeds if the image lacks
    it (skips the test if that fails, e.g. without a WAN uplink). Uses the
    serial console: netifd reads its proto handlers only at start, so it is
    restarted after an install."""
    installed = shell_command.run("apk info -e wireguard-tools")[2] == 0
    if not installed:
        out, _, rc = shell_command.run(
            "apk update >/dev/null 2>&1; apk add wireguard-tools 2>&1", timeout=300
        )
        if rc != 0:
            pytest.skip("cannot install wireguard-tools:\n" + "\n".join(out[-8:]))
        shell_command.run(
            "/etc/init.d/network restart; ubus -t 30 wait_for network.interface.lan",
            timeout=90,
        )
    yield shell_command
    if not installed:
        shell_command.run("apk del wireguard-tools")


@pytest.mark.xfail(
    reason="openwrt/openwrt#26538: wireguard ucode proto handler drops hex mtu "
    "and service-name listen_port"
)
def test_wireguard_hex_mtu_and_port_name(wireguard, record_property):
    """A WireGuard interface takes a hexadecimal MTU (0x578 = 1400) and a
    service name as listen port (openvpn = 1194), as the 25.12 handler did.
    If it fails, such existing configs silently get MTU 1420 and a random
    port, so peers can't reach the device.

    Known issue: openwrt/openwrt#26538 (main only: regression of the ucode
    proto handler, commit 41bc454)

    The ucode handler parses the MTU with int() ("0x578" -> 0) and gets the
    port through netifd's typed option, which drops names. For now expected
    to fail everywhere (XPASS where the shell handler wireguard.sh is still
    in the image).
    """
    shell = wireguard
    try:
        shell.run_check(
            "uci set network.kitest=interface && "
            "uci set network.kitest.proto=wireguard && "
            'uci set network.kitest.private_key="$(wg genkey)" && '
            "uci add_list network.kitest.addresses=10.254.0.1/24 && "
            "uci set network.kitest.mtu=0x578 && "
            "uci set network.kitest.listen_port=openvpn && "
            "uci commit network && reload_config"
        )
        up = wait_up(shell, "kitest")
        mtu = shell.run("cat /sys/class/net/kitest/mtu")[0]
        port = shell.run("wg show kitest listen-port")[0]
        services = shell.run("grep -w openvpn /etc/services")[0]
        record_property("mtu", "\n".join(mtu))
        record_property("listen_port", "\n".join(port))
        assert up, "WireGuard interface kitest did not come up"
        assert mtu == ["1400"], f"mtu 0x578 gave {mtu}"
        assert port == ["1194"], f"listen_port openvpn gave {port} ({services})"
    finally:
        shell.run("uci -q delete network.kitest; uci commit network; reload_config")


@pytest.fixture
def map_t(shell_command):
    """The MAP proto handler and the nat46 module, installed from the feeds if
    the image lacks them (skips the test if that fails, e.g. without a WAN
    uplink). netifd reads its proto handlers only at start, so it is
    restarted after an install."""
    installed = shell_command.run("apk info -e map kmod-nat46")[2] == 0
    if not installed:
        out, _, rc = shell_command.run(
            "apk update >/dev/null 2>&1; apk add map kmod-nat46 2>&1", timeout=300
        )
        if rc != 0:
            pytest.skip("cannot install map, kmod-nat46:\n" + "\n".join(out[-8:]))
        shell_command.run(
            "/etc/init.d/network restart; ubus -t 30 wait_for network.interface.lan",
            timeout=90,
        )
    yield shell_command
    if not installed:
        shell_command.run("apk del map kmod-nat46")


@pytest.mark.xfail(
    reason="openwrt/openwrt#25192: map.sh ignores option mtu for MAP-T, the "
    "nat46 device keeps mtu 16384",
    strict=False,
)
def test_map_t_applies_mtu(map_t, record_property):
    """A MAP-T interface gets the MTU set in its `mtu` option. If it fails,
    the nat46 device stays at 16384: full-size IPv4 packets grow by 20 bytes
    in translation and are dropped on a 1500-byte WAN, and since no
    "fragmentation needed" is ever sent back, bulk transfers stall.

    Known issue: openwrt/openwrt#25192

    map.sh passes `mtu` to the ip6tnl device of map-e/lw4o6 only; the map-t
    branch configures nat46 through /proc and never sets the MTU. Static
    setup, no ISP needed: the rule is RFC 7597 appendix A example 1, the
    tunlink is a static interface on an empty bridge whose ip6prefix the
    rule matches (mapcalc takes it as the delegated prefix), with a default
    route (map.sh depends on the route to :: through the tunlink).
    """
    shell = map_t
    try:
        # several short commands: the serial console drops long lines
        for section, options in (
            ("kitest_br", "type=bridge name=br-kitest bridge_empty=1"),
            ("kitest6", "device=br-kitest proto=static ip6gw=2001:db8:12:3400::fe"),
            ("kitest6", "metric=1024"),
            ("kitest", "proto=map maptype=map-t ipaddr=192.0.2.0 ip4prefixlen=24"),
            ("kitest", "ip6prefix=2001:db8:: ip6prefixlen=40 ealen=16 psidlen=8"),
            ("kitest", "offset=6 peeraddr=2001:db8:ffff::/64 tunlink=kitest6"),
            ("kitest", "mtu=1480"),
        ):
            kind = "device" if section.endswith("_br") else "interface"
            sets = [f"{section}={kind}"] + [f"{section}.{o}" for o in options.split()]
            shell.run_check(" && ".join(f"uci set network.{o}" for o in sets))
        shell.run_check(
            "uci add_list network.kitest6.ip6addr=2001:db8:12:3400::1/64 && "
            "uci add_list network.kitest6.ip6prefix=2001:db8:12:3400::/56 && "
            "uci commit network && reload_config"
        )
        up = wait_up(shell, "kitest", timeout=60)
        status = shell.run("ifstatus kitest")[0]
        rules = shell.run("cat /tmp/map-kitest.rules")[0]
        mtu = shell.run("cat /sys/class/net/map-kitest/mtu")[0]
        record_property("ifstatus", "\n".join(status))
        record_property("map_rules", "\n".join(rules))
        record_property("mtu", "\n".join(mtu))
        assert up, "MAP-T interface kitest did not come up:\n" + "\n".join(status)
        assert mtu == ["1480"], f"option mtu 1480 gave map-kitest mtu {mtu}"
    finally:
        shell.run(
            "uci -q delete network.kitest; uci -q delete network.kitest6; "
            "uci -q delete network.kitest_br; uci commit network; reload_config; "
            "sleep 3; [ -d /sys/class/net/map-kitest ] && "
            "echo del map-kitest > /proc/net/nat46/control"
        )


# Releases whose procd lacks e2010df98d + 511952252e (fixed on main since
# 56d9cd66a8, procd 2026-09-22)
PROCD_FORK_SIGNAL_RELEASES = ("24.10", "25.12")


def test_procd_stop_between_fork_and_exec(ssh_command, request, record_property):
    """procd stops a service instance with SIGTERM even when the stop comes
    right after the start, while the instance is still between fork() and
    exec(). 500 throwaway services are added and deleted at once over ubus;
    none may log procd's shutdown line or need a SIGKILL. If it fails, a
    quickly restarted service (e.g. unbound at boot) logs a fake
    "procd: - shutdown -", ignores the stop and is killed 5 s later, so it
    is down for that long.

    Known issue: openwrt/openwrt#26003 (24.10 and 25.12 only: the child
    runs procd's SIGTERM handler; fixed on main by procd e2010df98d and
    511952252e). On snapshot this is a plain regression test.
    """
    release = ssh_command.run_check(". /etc/openwrt_release; echo $DISTRIB_RELEASE")
    record_property("release", "\n".join(release))
    if release and release[0].startswith(PROCD_FORK_SIGNAL_RELEASES):
        request.applymarker(
            pytest.mark.xfail(
                reason="openwrt/openwrt#26003: procd runs its SIGTERM handler "
                "in a child stopped between fork and exec",
                strict=False,
            )
        )
    if ssh_command.run("ucode -e \"require('ubus')\"")[2] != 0:
        pytest.skip("no ucode with the ubus module in this image")
    prefix = "kitest_procd_"
    loop = (
        "let u = require('ubus').connect(); for (let i = 0; i < 500; i++) { "
        f"u.call('service', 'set', {{ name: '{prefix}' + i, instances: "
        "{ i: { command: [ '/bin/sleep', '600' ] } } }); "
        f"u.call('service', 'delete', {{ name: '{prefix}' + i }}); }}"
    )
    try:
        # Only the lines logged from now on (the ring buffer may wrap)
        ssh_command.run_check(
            "logread -f </dev/null > /tmp/kitest_procd.log 2>&1 & echo $! > /tmp/kitest_procd.pid"
        )
        time.sleep(1)
        ssh_command.run_check(f'ucode -e "{loop}"', timeout=240)
        time.sleep(8)  # procd sends SIGKILL term_timeout (5 s) after a stop
        ssh_command.run("kill $(cat /tmp/kitest_procd.pid)")
        log = ssh_command.run("cat /tmp/kitest_procd.log")[0]
        shutdowns = [line for line in log if "procd: - shutdown -" in line]
        kills = [line for line in log if "not stopped on SIGTERM" in line]
        left = ssh_command.run("ps w | grep -c '[s]leep 600'")[0]
        record_property("shutdown_lines", len(shutdowns))
        record_property("sigkills", len(kills))
        record_property("sleep_left", "\n".join(left))
        record_property("log_excerpt", "\n".join((shutdowns + kills)[:10]))
        assert not shutdowns and not kills, (
            f"{len(shutdowns)} of 500 stops logged procd's shutdown line, "
            f"{len(kills)} needed SIGKILL: {(shutdowns + kills)[:4]}"
        )
        assert left == ["0"], f"instances left running: {left}"
    finally:
        ssh_command.run(
            "kill $(cat /tmp/kitest_procd.pid) 2>/dev/null; "
            "rm -f /tmp/kitest_procd.log /tmp/kitest_procd.pid; "
            "ucode -e \"let u = require('ubus').connect(); "
            f"for (let i = 0; i < 500; i++) u.call('service', 'delete', "
            f"{{ name: '{prefix}' + i }});\""
        )


def xfail_ucode_fd_leak(shell, request):
    """xfail on the releases whose ucode keeps every include()d source file
    open (25.12.0 to 25.12.6); main and openwrt-25.12 have the fix
    ("ucode: close source files after their compilation")."""
    release = "".join(shell.run_check(". /etc/openwrt_release; echo $DISTRIB_RELEASE"))
    if re.fullmatch(r"25\.12\.[0-6]", release):
        request.applymarker(
            pytest.mark.xfail(
                reason="openwrt/openwrt#24598: ucode keeps include()d files open "
                "until the render ends (EMFILE)",
                strict=False,
            )
        )


def test_fw4_render_with_few_fds(ssh_command, request, record_property):
    """firewall4 renders its ruleset with only 16 file descriptors. If it
    fails, ucode leaks one fd per include()d template, and `fw4 reload`
    with a large config (many zones, reflected redirects) dies with
    "No file descriptors available".

    Known issue: openwrt/openwrt#24598 (xfail on 25.12.0 to 25.12.6)

    The default config needs 4 fds with the fix and ~64 without it.
    """
    if ssh_command.run("[ -x /sbin/fw4 ]")[2] != 0:
        pytest.skip("no firewall4 in this image")
    xfail_ucode_fd_leak(ssh_command, request)
    _, err, rc = ssh_command.run(
        "ulimit -n 16; ACTION=print utpl -S /usr/share/firewall4/main.uc >/dev/null"
    )
    record_property("stderr", "\n".join(err))
    assert rc == 0, f"fw4 render failed with ulimit -n 16: {err[:3]}"


def test_rpcd_reload_keeps_fds(ssh_command, request, record_property):
    """`/etc/init.d/rpcd reload` doesn't leave open files behind in rpcd.
    If it fails, rpcd's ucode plugins (e.g. LuCI's) leak their source files
    on every reload until rpcd runs out of file descriptors.

    Known issue: openwrt/openwrt#24598 (xfail on 25.12.0 to 25.12.6)
    """
    xfail_ucode_fd_leak(ssh_command, request)
    count = "ls /proc/$(pidof rpcd)/fd | wc -l"
    before = int(ssh_command.run_check(count)[0])
    for _ in range(5):
        ssh_command.run_check(
            "/etc/init.d/rpcd reload; sleep 3; ubus -t 15 wait_for session"
        )
    after = int(ssh_command.run_check(count)[0])
    files = ssh_command.run("ls -l /proc/$(pidof rpcd)/fd | grep -F .uc")[0]
    record_property("rpcd_fds", f"{before} -> {after}")
    assert after <= before + 1, f"rpcd fds {before} -> {after} after 5 reloads: {files}"


@pytest.fixture
def umdns(shell_command):
    """umdns, the one service shipping a seccomp filter, installed from the
    release feeds if the image lacks it (skips the test if that fails, e.g.
    without a WAN uplink, or if the image has no seccomp support)."""
    installed = shell_command.run("apk info -e umdns")[2] == 0
    if not installed:
        out, _, rc = shell_command.run(
            "apk update >/dev/null 2>&1; apk add umdns 2>&1", timeout=300
        )
        if rc != 0:
            pytest.skip("cannot install umdns:\n" + "\n".join(out[-8:]))
    if shell_command.run("[ -f /etc/seccomp/umdns.json ]")[2] != 0:
        pytest.skip("no /etc/seccomp/umdns.json: image without seccomp support")
    jail = shell_command.run("uci -q get umdns.@umdns[-1].jail")[0]
    yield shell_command
    if installed:
        value = jail[0] if jail else "1"
        shell_command.run(
            f"uci set umdns.@umdns[-1].jail={value}; uci commit umdns; "
            "/etc/init.d/umdns restart"
        )
    else:
        shell_command.run("/etc/init.d/umdns stop; apk del umdns")


def umdns_process(shell, jail):
    """Starts umdns with `option jail` set to `jail` and returns its
    Seccomp/TracerPid status lines and the command lines of its ancestors."""
    shell.run_check(
        f"uci set umdns.@umdns[-1].jail={jail} && uci commit umdns && "
        "/etc/init.d/umdns restart && ubus -t 10 wait_for umdns && sleep 3"
    )
    return shell.run_check(
        "p=$(pidof umdns | cut -d' ' -f1) && [ -n \"$p\" ] && "
        "grep -E '^(Seccomp|TracerPid):' /proc/$p/status && "
        "while p=$(awk '/^PPid:/ {print $2}' /proc/$p/status) && [ \"$p\" -gt 1 ]; "
        "do echo \"parent: $(tr '\\0' ' ' < /proc/$p/cmdline)\"; done"
    )


@pytest.mark.xfail(
    reason="openwrt/procd#75: service with seccomp and no jail runs unfiltered "
    "under seccomp-trace",
    strict=False,
)
def test_procd_seccomp_without_jail(umdns, record_property):
    """A service with a seccomp filter runs with that filter enforced when
    its jail is turned off (umdns with `option jail 0`). If it fails, the
    service runs unfiltered under the syscall tracer, which also writes a
    trace into /tmp.

    Known issue: openwrt/procd#75

    procd starts a service with a seccomp filter but no jail through
    /sbin/seccomp-trace, which since it became the profile generator runs
    it as `ujail -m trace` without the filter. The jailed case (`jail 1`)
    is the control: it must be filtered too.
    """
    shell = umdns
    jailed = umdns_process(shell, 1)
    unjailed = umdns_process(shell, 0)
    record_property("umdns_jail_1", "\n".join(jailed))
    record_property("umdns_jail_0", "\n".join(unjailed))
    assert "Seccomp:\t2" in jailed and "TracerPid:\t0" in jailed, (
        f"jailed umdns not filtered: {jailed}"
    )
    assert "Seccomp:\t2" in unjailed and "TracerPid:\t0" in unjailed, (
        f"umdns with jail 0 not filtered or traced: {unjailed}"
    )
    assert not any(
        "seccomp-trace" in line or "-m trace" in line for line in unjailed
    ), f"umdns with jail 0 runs under the tracer: {unjailed}"
