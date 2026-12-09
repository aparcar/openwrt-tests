"""The DUT's LAN bridge with its default configuration, seen from the DUT
itself: link, address and a neighbour on the wire.

The bridge is br-lan on most devices; Realtek switches name it `switch`
(board.json) and put LAN on its VLAN 1 (`switch.1`)."""

import json
from ipaddress import IPv4Interface
from time import monotonic, sleep

from conftest import ubus_call


def lan_device(shell_command, timeout=60):
    """The LAN interface's Linux device (br-lan, switch.1, ...), once netifd
    has it up. Right after boot the interface isn't registered yet (ubus:
    "Not found"), so wait: a test must not depend on running after
    test_lan_wait_for_network."""
    deadline = monotonic() + timeout

    while True:
        output, _, exitcode = shell_command.run(
            "ubus -t 10 call network.interface.lan status"
        )
        if exitcode == 0:
            status = json.loads("\n".join(output) or "{}")
            if status.get("up") and status.get("l3_device"):
                return status["l3_device"]

        assert monotonic() < deadline, f"LAN interface not up within {timeout} s"
        sleep(1)


def wait_for_link_local(shell_command, device, timeout=30):
    """Wait until `device` has an IPv6 link-local address that passed
    duplicate address detection. While it is tentative, traffic to ff02::1
    has no source address ("sendto: Address not available")."""
    deadline = monotonic() + timeout

    while True:
        # /proc/net/if_inet6: address ifindex prefixlen scope flags name;
        # scope 0x20 = link, flags 0x40 = tentative, 0x08 = DAD failed
        for line in shell_command.run("cat /proc/net/if_inet6")[0]:
            fields = line.split()
            if (
                len(fields) == 6
                and fields[5] == device
                and int(fields[3], 16) == 0x20
                and not int(fields[4], 16) & 0x48
            ):
                return

        assert monotonic() < deadline, (
            f"{device} has no usable IPv6 link-local address within {timeout} s"
        )
        sleep(1)


def test_lan_wait_for_link_ready(shell_command):
    """The LAN bridge comes up and starts forwarding within 60 seconds of
    boot. If it doesn't, nothing on the LAN ports can reach the device."""
    bridge = (
        shell_command.run("jsonfilter -i /etc/board.json -e @.bridge.name")[0]
        or ["br-lan"]
    )[0]
    deadline = monotonic() + 60

    while monotonic() < deadline:
        if (
            shell_command.run(f"dmesg | grep '{bridge}: port' | grep forwarding")[2]
            == 0
        ):
            return

        sleep(1)

    assert False, "LAN interface did not come up within 60 seconds"


def test_lan_wait_for_network(shell_command):
    """netifd brings the LAN interface up with an IPv4 address within 60
    seconds. Without it the web interface and SSH are unreachable from the
    LAN."""
    deadline = monotonic() + 60

    while monotonic() < deadline:
        if ubus_call(shell_command, "network.interface.lan", "status").get(
            "ipv4-address"
        ):
            return

        sleep(1)

    assert False, "LAN interface did not come up within 60 seconds"


def test_lan_interface_address(shell_command, env):
    """The LAN bridge has OpenWrt's default address, 192.168.1.1/24. Users
    rely on it to reach a freshly flashed device.

    A target can override the expected address with `openwrt.lan_ipv4` in
    its YAML, for example when it uses an isolated test subnet.
    """
    expected_address = env.config.data.get("openwrt", {}).get(
        "lan_ipv4", "192.168.1.1/24"
    )

    addresses = shell_command.get_ip_addresses(lan_device(shell_command))
    assert addresses[0] == IPv4Interface(expected_address)


def test_lan_interface_has_neighbor(shell_command):
    """All three IPv6 all-nodes pings (ff02::1) on the LAN bridge get an
    answer, so IPv6 link-local traffic works on the LAN.

    The DUT answers this ping itself too, so it doesn't prove that another
    host is attached.
    """
    device = lan_device(shell_command)
    wait_for_link_local(shell_command, device)

    assert "3 packets transmitted, 3 packets received" in "\n".join(
        shell_command.run(f"ping -c 3 ff02::1%{device}")[0]
    )
