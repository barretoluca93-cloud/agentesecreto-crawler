"""Public-only DNS resolution happens on the actual connection, not just preflight."""
import asyncio
import ipaddress
import socket
from urllib.parse import urlsplit, urlunsplit

import aiohttp
from aiohttp.abc import AbstractResolver


class CrawlError(ValueError):
    pass


def public_ip(value: str) -> bool:
    try:
        ip = ipaddress.ip_address(value.split('%')[0])
        if isinstance(ip, ipaddress.IPv6Address) and ip.ipv4_mapped:
            ip = ip.ipv4_mapped
        return ip.is_global and not ip.is_multicast and not ip.is_reserved
    except ValueError:
        return False


def normalize_url(value: str) -> str:
    if len(value) > 4096 or any(ord(c) < 32 for c in value) or '\\' in value:
        raise CrawlError('URL inválida.')
    parts = urlsplit(value)
    host = (parts.hostname or '').rstrip('.').lower()
    if parts.scheme.lower() not in ('http', 'https') or not host or parts.username or parts.password:
        raise CrawlError('Use uma URL HTTP ou HTTPS pública, sem credenciais.')
    try:
        port = parts.port
        host = host.encode('idna').decode('ascii')
    except (ValueError, UnicodeError) as exc:
        raise CrawlError('Domínio ou porta inválidos.') from exc
    if port is not None and port not in (80, 443):
        raise CrawlError('Somente portas 80 e 443 são permitidas.')
    if host == 'localhost' or host.endswith(('.localhost', '.local', '.internal', '.test')) or '%' in host:
        raise CrawlError('Endereços internos são bloqueados.')
    try:
        ipaddress.ip_address(host)
    except ValueError:
        if '.' not in host:
            raise CrawlError('Informe um domínio público completo.')
    else:
        if not public_ip(host):
            raise CrawlError('IPs privados, locais e de metadados são bloqueados.')
    netloc = f'[{host}]' if ':' in host else host
    if port and port != (443 if parts.scheme == 'https' else 80):
        netloc += f':{port}'
    path = parts.path or '/'
    return urlunsplit((parts.scheme.lower(), netloc, path, parts.query, ''))


def _strip_www(host: str) -> str:
    return host[4:] if host.startswith('www.') else host


def in_scope(url: str, root: str, include_subdomains: bool) -> bool:
    """`exemplo.com` and `www.exemplo.com` are the same site; other subdomains need opt-in."""
    host = _strip_www(urlsplit(url).hostname or '')
    base = _strip_www(urlsplit(root).hostname or '')
    if not host or not base:
        return False
    return host == base or (include_subdomains and host.endswith('.' + base))


class PublicResolver(AbstractResolver):
    async def resolve(self, host, port=0, family=socket.AF_UNSPEC):
        addresses = await asyncio.get_running_loop().getaddrinfo(
            host, port, type=socket.SOCK_STREAM, family=socket.AF_UNSPEC,
        )
        if not addresses or any(not public_ip(item[4][0]) for item in addresses):
            raise CrawlError('DNS bloqueado: o domínio aponta para um endereço não público.')
        return [dict(hostname=host, host=item[4][0], port=port, family=item[0],
                     proto=item[2], flags=socket.AI_NUMERICHOST) for item in addresses]

    async def close(self):
        pass


def connector():
    return aiohttp.TCPConnector(resolver=PublicResolver(), use_dns_cache=False, limit=4)
