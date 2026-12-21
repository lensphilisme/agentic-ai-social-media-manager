"""Bounded outbound HTTP with public-address validation and DNS pinning.

Never attach provider credentials to arbitrary URLs. Redirect destinations are
validated independently and credentialled requests stay on the allowed hosts.
"""
from __future__ import annotations

import ipaddress
import socket
import time
from concurrent.futures import ThreadPoolExecutor, TimeoutError as FutureTimeout
from threading import BoundedSemaphore
from urllib.parse import urljoin, urlsplit

import requests
from requests.adapters import HTTPAdapter


_DOWNLOAD_WORKERS = 8
_download_pool = ThreadPoolExecutor(max_workers=_DOWNLOAD_WORKERS, thread_name_prefix='bounded-download')
_download_slots = BoundedSemaphore(_DOWNLOAD_WORKERS)

# Wave 22: socket.getaddrinfo has no timeout parameter and a hung
# resolver previously pinned a download-pool worker (and its slot)
# for as long as the OS resolver felt like it — 8 hung lookups
# wedged all outbound fetching. Resolution now runs on its own
# bounded pool: the caller waits at most dns_timeout_s, and the
# semaphore is released only when the underlying getaddrinfo
# actually returns, so timed-out lookups cannot pile up unbounded
# threads — when every resolver slot is stuck, new lookups fail
# fast (within their own timeout) instead of queueing forever.
_DNS_WORKERS = 8
_dns_pool = ThreadPoolExecutor(max_workers=_DNS_WORKERS, thread_name_prefix='bounded-dns')
_dns_slots = BoundedSemaphore(_DNS_WORKERS)


def _dns_timeout(explicit: float | None) -> float:
    if explicit is not None:
        value = explicit
    else:
        try:
            from config.settings import settings

            value = float(getattr(settings, 'dns_timeout_s', 5.0))
        except Exception:
            value = 5.0
    try:
        value = float(value)
    except (TypeError, ValueError):
        value = 5.0
    if value != value:  # NaN
        value = 5.0
    return max(0.1, min(30.0, value))


def _resolve_bounded(host: str, port: int, timeout: float):
    """getaddrinfo with a hard caller-side deadline.

    Raises RuntimeError on timeout / resolver saturation;
    socket.gaierror propagates for ordinary resolution failure.
    """
    deadline = time.monotonic() + timeout
    if not _dns_slots.acquire(timeout=timeout):
        raise RuntimeError('Could not resolve outbound URL (resolver busy)')
    try:
        future = _dns_pool.submit(
            socket.getaddrinfo, host, port, type=socket.SOCK_STREAM)
    except BaseException:
        _dns_slots.release()
        raise
    # Slot frees when the OS call truly finishes, not when the
    # caller gives up — that is what bounds stuck-thread growth.
    future.add_done_callback(lambda _: _dns_slots.release())
    try:
        return future.result(timeout=max(0.0, deadline - time.monotonic()))
    except FutureTimeout:
        raise RuntimeError(
            'Could not resolve outbound URL (DNS timeout)') from None


def public_destination(url: str, *, allowed_hosts: set[str] | None = None,
                       dns_timeout: float | None = None) -> tuple[str, int, str]:
    try:
        parsed = urlsplit(url)
        host = (parsed.hostname or "").lower().rstrip(".")
        port = parsed.port or (443 if parsed.scheme == "https" else 80)
    except ValueError as exc:
        raise RuntimeError("Invalid outbound URL") from exc
    if (len(url) > 8192 or parsed.scheme not in {"http", "https"} or not host
            or parsed.username is not None
            or parsed.password is not None or parsed.fragment or port not in {80, 443}
            or any(ord(c) < 33 or ord(c) == 127 for c in url) or "\\" in url):
        raise RuntimeError("Only public HTTP/HTTPS URLs on standard ports are allowed")
    try:
        host = host.encode("idna").decode("ascii")
    except (UnicodeError, ValueError) as exc:
        raise RuntimeError("Invalid outbound URL") from exc
    if allowed_hosts is not None and (parsed.scheme != "https" or host not in allowed_hosts):
        raise RuntimeError("URL is not an approved provider destination")
    try:
        addresses = _resolve_bounded(host, port, _dns_timeout(dns_timeout))
    except (socket.gaierror, UnicodeError) as exc:
        raise RuntimeError("Could not resolve outbound URL") from exc
    ips = list(dict.fromkeys(str(row[4][0]) for row in addresses))
    # Wave 92: NAT64 well-known/local-use prefixes (64:ff9b::/96,
    # 64:ff9b:1::/48) report is_global=True while embedding an IPv4
    # address — 64:ff9b::a9fe:a9fe is the cloud metadata address
    # behind a NAT64 gateway. Judge the embedded address too.
    def _blocked(ip: str) -> bool:
        addr = ipaddress.ip_address(ip)
        if not addr.is_global or addr.is_multicast:
            return True
        if isinstance(addr, ipaddress.IPv6Address) and (
                addr in ipaddress.ip_network("64:ff9b::/96")
                or addr in ipaddress.ip_network("64:ff9b:1::/48")):
            embedded = ipaddress.IPv4Address(int(addr) & 0xFFFFFFFF)
            return not embedded.is_global or embedded.is_multicast
        return False
    if not ips or any(_blocked(ip) for ip in ips):
        raise RuntimeError("Private, loopback, link-local, and reserved destinations are blocked")
    return host, port, ips[0]


class _PinnedAdapter(HTTPAdapter):
    def __init__(self, host: str, port: int, ip: str) -> None:
        self.host, self.port, self.ip = host, port, ip
        super().__init__(max_retries=0)

    def get_connection_with_tls_context(self, request, verify, proxies=None, cert=None):
        scheme = urlsplit(request.url).scheme
        kwargs = {"assert_hostname": self.host, "server_hostname": self.host} if scheme == "https" else {}
        return self.poolmanager.connection_from_host(self.ip, self.port, scheme, pool_kwargs=kwargs)

    # Compatibility with requests 2.32.0, before the TLS-context hook was added.
    def get_connection(self, url, proxies=None):
        return self.get_connection_with_tls_context(type("Request", (), {"url": url})(), True)


def safe_get(url: str, *, max_bytes: int = 15 * 1024 * 1024, timeout: float = 30,
             headers: dict[str, str] | None = None, allowed_hosts: set[str] | None = None,
             max_redirects: int = 4) -> requests.Response:
    if not _download_slots.acquire(blocking=False):
        raise RuntimeError('Outbound download capacity is busy')
    deadline = time.monotonic() + timeout
    try:
        future = _download_pool.submit(_fetch, url, max_bytes=max_bytes, deadline=deadline, headers=headers, allowed_hosts=allowed_hosts, max_redirects=max_redirects)
    except BaseException:
        _download_slots.release()
        raise
    future.add_done_callback(lambda _: _download_slots.release())
    try:
        return future.result(timeout=max(0, deadline - time.monotonic()))
    except FutureTimeout:
        future.cancel()
        raise RuntimeError('Outbound request deadline exceeded') from None


def safe_post(url: str, *, body: bytes, max_bytes: int = 64 * 1024, timeout: float = 10,
              headers: dict[str, str] | None = None) -> requests.Response:
    """Bounded outbound POST with the same DNS-pinned public-destination
    validation as safe_get. Redirects are NOT followed (a 3xx is returned
    to the caller as-is): following one would re-send the signed body to
    a second destination the user never configured."""
    if len(body) > 1024 * 1024:
        raise RuntimeError("Outbound request body exceeds the limit")
    if not _download_slots.acquire(blocking=False):
        raise RuntimeError('Outbound download capacity is busy')
    deadline = time.monotonic() + timeout
    try:
        future = _download_pool.submit(
            _fetch, url, max_bytes=max_bytes, deadline=deadline, headers=headers,
            allowed_hosts=None, max_redirects=0, method="POST", body=body)
    except BaseException:
        _download_slots.release()
        raise
    future.add_done_callback(lambda _: _download_slots.release())
    try:
        return future.result(timeout=max(0, deadline - time.monotonic()))
    except FutureTimeout:
        future.cancel()
        raise RuntimeError('Outbound request deadline exceeded') from None


def _fetch(url: str, *, max_bytes: int, deadline: float, headers: dict[str, str] | None,
           allowed_hosts: set[str] | None, max_redirects: int,
           method: str = "GET", body: bytes | None = None) -> requests.Response:
    current = url
    for hop in range(max_redirects + 1):
        if time.monotonic() >= deadline:
            raise RuntimeError("Outbound request deadline exceeded")
        # DNS gets at most the configured bound AND at most what is
        # left of this fetch's overall deadline, whichever is less.
        host, port, ip = public_destination(
            current, allowed_hosts=allowed_hosts,
            dns_timeout=min(_dns_timeout(None),
                            max(0.1, deadline - time.monotonic())))
        if time.monotonic() >= deadline:
            raise RuntimeError('Outbound request deadline exceeded')
        with requests.Session() as session:
            session.trust_env = False  # Proxy environment variables must not bypass destination checks.
            session.mount(urlsplit(current).scheme + "://", _PinnedAdapter(host, port, ip))
            request_headers = dict(headers or {})
            request_headers["Host"] = f"[{host}]" if ":" in host else host
            with session.request(method, current, data=body, headers=request_headers, timeout=max(.1, min(10, deadline - time.monotonic())), stream=True,
                             allow_redirects=False) as response:
                if method == "GET" and response.status_code in {301, 302, 303, 307, 308}:
                    location = response.headers.get("location")
                    if not location or hop == max_redirects:
                        raise RuntimeError("Invalid or excessive outbound redirects")
                    target = urljoin(current, location)
                    # Wave 19: any credential-shaped header (not just
                    # Authorization/x-goog-api-key) must never follow a
                    # redirect to another host, and credentials must
                    # never downgrade https -> http even same-host.
                    def _sensitive(name: str) -> bool:
                        lowered = name.lower()
                        return (lowered in {"authorization", "cookie",
                                            "proxy-authorization"}
                                or "api-key" in lowered
                                or "secret" in lowered
                                or "token" in lowered)
                    if headers and any(_sensitive(k) for k in headers):
                        if urlsplit(target).hostname != urlsplit(current).hostname:
                            raise RuntimeError("Credentialled cross-host redirects are blocked")
                        if (urlsplit(current).scheme == "https"
                                and urlsplit(target).scheme != "https"):
                            raise RuntimeError("Credentialled https downgrade redirects are blocked")
                    current = target
                    continue
                chunks, total = [], 0
                for chunk in response.iter_content(65536):
                    if time.monotonic() >= deadline:
                        raise RuntimeError("Outbound request deadline exceeded")
                    total += len(chunk)
                    if total > max_bytes:
                        raise RuntimeError("Outbound response exceeds the download limit")
                    chunks.append(chunk)
                response._content = b"".join(chunks)
                response._content_consumed = True
                return response
    raise RuntimeError("Excessive outbound redirects")
