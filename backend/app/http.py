"""Shared httpx clients. Tests swap the transport with `set_transport`."""

import httpx

_transport: httpx.BaseTransport | None = None
_async_transport: httpx.AsyncBaseTransport | None = None

USER_AGENT = "Subfeed/0.1 (local app)"


def set_transport(
    transport: httpx.BaseTransport | None, async_transport: httpx.AsyncBaseTransport | None = None
) -> None:
    global _transport, _async_transport
    _transport = transport
    _async_transport = async_transport


def client(timeout: float = 20.0) -> httpx.Client:
    return httpx.Client(transport=_transport, timeout=timeout, headers={"User-Agent": USER_AGENT})


def async_client(timeout: float = 20.0) -> httpx.AsyncClient:
    return httpx.AsyncClient(
        transport=_async_transport, timeout=timeout, headers={"User-Agent": USER_AGENT}
    )
