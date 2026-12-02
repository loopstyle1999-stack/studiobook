"""Where this machine can be reached from, for the LAN sharing screen.

Kept dependency-free and side-effect-free so the desktop launcher and the web
pages can both ask the same question: which addresses could a phone on the same
Wi-Fi actually open?
"""
import re
import socket


def is_usable(ip: str) -> bool:
    """True for an address somebody else on the network could type in."""
    if not ip:
        return False
    if ip.startswith("127.") or ip.startswith("169.254."):
        return False
    return ip not in ("0.0.0.0", "::1", "::")


def _rank(ip: str) -> int:
    """Lower is more likely to be the address a phone on this Wi-Fi can reach.

    Home routers hand out 192.168.x.x, offices often 10.x.x.x. The 198.18/15
    range belongs to VPN clients and benchmark tools, and 100.64/10 to carrier
    NAT, so both go last even when the OS reports them as the default route.
    """
    if ip.startswith("192.168."):
        return 0
    if ip.startswith("10."):
        return 1
    if re.match(r"172\.(1[6-9]|2\d|3[01])\.", ip):
        return 2
    if ip.startswith("100."):
        return 8
    if ip.startswith("198.18.") or ip.startswith("198.19."):
        return 9
    return 5


def primary_ip():
    """The address this machine uses to reach the router: the best one to hand out.

    Connecting a UDP socket sends no packet, it only makes the OS pick the
    interface it would use, which is the one the phone can reach.
    """
    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        sock.connect(("10.255.255.255", 1))
        return sock.getsockname()[0]
    except OSError:
        return None
    finally:
        sock.close()


def lan_ips():
    """Every IPv4 address a phone on the same network could use, best first."""
    found = []
    primary = primary_ip()
    if primary and is_usable(primary):
        found.append(primary)
    try:
        for info in socket.getaddrinfo(socket.gethostname(), None, socket.AF_INET):
            ip = info[4][0]
            if is_usable(ip) and ip not in found:
                found.append(ip)
    except OSError:
        pass
    return sorted(found, key=_rank)


def share_links(port: int, scheme: str = "http"):
    """Ready-to-type base URLs, e.g. ``http://192.168.1.5:5000``."""
    return [f"{scheme}://{ip}:{port}" for ip in lan_ips()]
