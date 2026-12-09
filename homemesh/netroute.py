"""Is there a way from this computer to an address, other than the default one?

A paired computer's VPN address is worth trying only when this computer is in
that VPN too. Then the kernel has a route of its own to the address (Tailscale
keeps one to each computer of the tailnet, WireGuard one to its network).
Otherwise the packets would leave through the default route, to the internet,
and get lost there, or worse: many internet providers use Tailscale's
100.64.0.0/10 inside their own networks. The kernel's answer, through netlink
as `ip route get fibmatch ADDRESS` gets it, takes a fraction of a millisecond
and sends nothing.

Standard library only: helper/homemesh-route imports this module too.
"""

import errno
import ipaddress
import os
import socket
import struct

RTM_NEWROUTE, RTM_GETROUTE = 24, 26
NLMSG_ERROR = 2
NLM_F_REQUEST = 1
RTM_F_FIB_MATCH = 0x2000  # the matching route itself, with its prefix (Linux 4.13)
RTA_DST = 1
RTN_UNICAST, RTN_LOCAL = 1, 2
# What the kernel says when no route leads there, or one that refuses.
NO_WAY = (errno.ENETUNREACH, errno.EHOSTUNREACH, errno.EINVAL, errno.EACCES, errno.EPERM)


def routed(address):
    """True when a route other than the default one leads to `address`: through
    a VPN interface, or on the local network. Also True when the kernel cannot
    be asked: then the address is tried, as before this check."""
    try:
        ip = ipaddress.ip_address(address.split("%")[0])
    except ValueError:
        return False
    family = socket.AF_INET if ip.version == 4 else socket.AF_INET6
    body = struct.pack("=8BI", family, ip.max_prefixlen, 0, 0, 0, 0, 0, 0, RTM_F_FIB_MATCH)
    body += struct.pack("=HH", 4 + len(ip.packed), RTA_DST) + ip.packed  # 4 or 16 bytes: aligned
    sequence = os.getpid() & 0xFFFF or 1
    request = struct.pack("=IHHII", 16 + len(body), RTM_GETROUTE, NLM_F_REQUEST, sequence, 0) + body
    try:
        with socket.socket(socket.AF_NETLINK, socket.SOCK_RAW, socket.NETLINK_ROUTE) as sock:
            sock.settimeout(1)
            sock.send(request)
            reply = sock.recv(65536)
    except (OSError, AttributeError):  # no netlink here (a sandbox, not Linux)
        return True
    if len(reply) < 20:
        return True
    kind = struct.unpack_from("=H", reply, 4)[0]
    if kind == NLMSG_ERROR:
        return -struct.unpack_from("=i", reply, 16)[0] not in NO_WAY
    if kind != RTM_NEWROUTE or len(reply) < 28:
        return True
    prefix, route_type = reply[17], reply[23]
    return prefix > 0 and route_type in (RTN_UNICAST, RTN_LOCAL)
