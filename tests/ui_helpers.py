"""Shared support for offline Streamlit AppTest runs on Windows."""

import socket


_ORIGINAL_SOCKETPAIR = socket.socketpair
_ORIGINAL_SOCKET_CONNECT = socket.socket.connect


def _streamlit_socketpair(*args, **kwargs):
    """Create Streamlit's Windows event-loop pipe while restoring the guard immediately."""
    guarded_connect = socket.socket.connect
    socket.socket.connect = _ORIGINAL_SOCKET_CONNECT
    try:
        return _ORIGINAL_SOCKETPAIR(*args, **kwargs)
    finally:
        socket.socket.connect = guarded_connect
