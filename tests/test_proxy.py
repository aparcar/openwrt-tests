"""uclient-fetch honours the standard proxy environment variables.

Relates to openwrt/openwrt#27233: the apk/libuclient URL backend
(openwrt/openwrt#26041) ignores proxy settings, so apk can't fetch through a
proxy. openwrt/uclient#29 reworks proxy handling in uclient-fetch -- adding the
uppercase *_PROXY aliases, no_proxy matching and an HTTPS CONNECT tunnel -- and
adds the uclient_set_url_with_proxy() API the backend needs.

What these check, with no proxy server, no extra packages and no WAN:
uclient-fetch prints "Connecting to <addr>:<port>" for the endpoint it actually
dials -- the proxy when one is used, the target otherwise (uclient-fetch.c
msg_connecting(), reached once uclient_connect() has a peer). Pointing a proxy
variable at a loopback port and reading that line tells us the route.

The endpoint is the device's own dropbear (127.0.0.1:22): it is always
listening, so the connect gets far enough to print the line, then fails
harmlessly (dropbear is not a proxy). A closed loopback port would be rejected
by the firewall before the line prints, and a direct/bypassed fetch to the
reserved .invalid host never reaches it either. Every fetch is meant to fail;
only the "Connecting to" line matters.

Scope: stock uclient-fetch already honours the lowercase http_proxy/https_proxy
(test_http_proxy_forward passes everywhere). The two xfail tests cover what
openwrt/uclient#29 adds and current firmware lacks. The CONNECT tunnel itself
is not separately observable here (stock also routes HTTPS to the proxy, just
without a real tunnel) -- the PR's cram suite covers it -- and apk/libuclient
still needs the companion change to call the new API.
"""

import pytest

TARGET_HOST = "proxy-test.invalid"
# A loopback port with a live listener (dropbear), so the connect reaches the
# "Connecting to <addr>:<port>" print. See the module docstring.
PROXY = "127.0.0.1:22"
PROXY_LINE = f"Connecting to {PROXY}"


def _fetch_route(ssh_command, env, url):
    """uclient-fetch's output (stdout+stderr) for a fetch with `env` set. Not
    quiet, so the "Connecting to ..." line prints; the fetch itself is expected
    to fail (dropbear is not a proxy, or the target does not resolve)."""
    out, err, _ = ssh_command.run(
        f"{env} uclient-fetch -T 3 -O /dev/null {url}", timeout=30
    )
    return "\n".join(out + err)


def test_http_proxy_forward(ssh_command, record_property):
    """http_proxy routes a plain HTTP fetch through the proxy: uclient-fetch
    dials the proxy address, not the target. A failure means HTTP package
    downloads can't use a proxy at all. This already works today and is the
    positive control for the method.

    Regression: openwrt/openwrt#27233
    """
    out = _fetch_route(
        ssh_command, f"http_proxy=http://{PROXY}", f"http://{TARGET_HOST}/path"
    )
    record_property("fetch_output", out)
    assert PROXY_LINE in out, out


@pytest.mark.xfail(
    reason="openwrt/openwrt#27233: uppercase *_PROXY ignored; fixed by openwrt/uclient#29",
    strict=False,
)
def test_uppercase_proxy_env(ssh_command, record_property):
    """The uppercase HTTP_PROXY alias is honoured when the lowercase variable is
    unset, so uclient-fetch dials the proxy. A failure means proxy settings
    given only in the conventional uppercase form are ignored. Stock
    uclient-fetch reads only lowercase http_proxy; openwrt/uclient#29 adds the
    uppercase fallback.

    Regression: openwrt/openwrt#27233
    """
    out = _fetch_route(
        ssh_command, f"HTTP_PROXY=http://{PROXY}", f"http://{TARGET_HOST}/path"
    )
    record_property("fetch_output", out)
    assert PROXY_LINE in out, out


@pytest.mark.xfail(
    reason="openwrt/openwrt#27233: no_proxy not honoured; fixed by openwrt/uclient#29",
    strict=False,
)
def test_no_proxy_bypass(ssh_command, record_property):
    """no_proxy makes a matching host bypass the proxy and connect directly, so
    uclient-fetch never dials the proxy address. A failure means a configured
    no_proxy exception is ignored and the request still goes to the proxy.
    Today uclient-fetch ignores no_proxy; openwrt/uclient#29 adds the matching.

    Regression: openwrt/openwrt#27233
    """
    out = _fetch_route(
        ssh_command,
        f"http_proxy=http://{PROXY} no_proxy={TARGET_HOST}",
        f"http://{TARGET_HOST}/path",
    )
    record_property("fetch_output", out)
    assert PROXY_LINE not in out, out
