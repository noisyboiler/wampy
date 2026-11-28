# This Source Code Form is subject to the terms of the Mozilla Public
# License, v. 2.0. If a copy of the MPL was not distributed with this
# file, You can obtain one at http://mozilla.org/MPL/2.0/.

import socket
import ssl

import pytest

from wampy.backends import async_adapter
from wampy.transports.websocket.connection import SecureWebSocket

# self-signed, for ``localhost`` only (no IP address SANs)
CERT = './wampy/testing/keys/server_cert.pem'
KEY = './wampy/testing/keys/server_key.pem'


@pytest.fixture
def tls_server_port():
    """ A TLS server on 127.0.0.1 presenting the test certificate. """
    context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    context.load_cert_chain(CERT, KEY)

    listener = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    listener.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    listener.bind(('127.0.0.1', 0))
    listener.listen(5)

    def serve():
        while True:
            conn, _ = listener.accept()
            try:
                tls_conn = context.wrap_socket(conn, server_side=True)
                tls_conn.close()
            except (ssl.SSLError, OSError):
                # the client refused our certificate
                conn.close()

    server = async_adapter.spawn(serve)
    yield listener.getsockname()[1]
    server.kill()
    listener.close()


def connect(url, certificate_path=CERT):
    websocket = SecureWebSocket(url, certificate_path=certificate_path)
    websocket._connect()
    return websocket


def test_verifies_trusted_certificate_for_matching_host(tls_server_port):
    websocket = connect('wss://localhost:{}'.format(tls_server_port))

    assert websocket.socket.server_hostname == 'localhost'
    assert websocket.socket.version() in ('TLSv1.2', 'TLSv1.3')
    websocket.disconnect()


def test_rejects_certificate_for_a_different_host(tls_server_port):
    # the certificate is trusted, but it was not issued for "127.0.0.1"
    with pytest.raises(ssl.SSLCertVerificationError) as exc_info:
        connect('wss://127.0.0.1:{}'.format(tls_server_port))

    assert 'match' in exc_info.value.verify_message.lower()


def test_rejects_untrusted_certificate(tls_server_port):
    # without ``cert_path`` only the system's CAs are trusted, which have
    # not signed the self-signed test certificate.
    with pytest.raises(ssl.SSLCertVerificationError):
        connect(
            'wss://localhost:{}'.format(tls_server_port),
            certificate_path=None,
        )


def test_context_is_secure():
    websocket = SecureWebSocket('wss://localhost:9443', certificate_path=CERT)
    context = websocket.ssl_context

    assert context.check_hostname is True
    assert context.verify_mode == ssl.CERT_REQUIRED
    assert context.minimum_version >= ssl.TLSVersion.TLSv1_2
    ciphers = [cipher['name'] for cipher in context.get_ciphers()]
    assert not [name for name in ciphers if '3DES' in name or 'RC4' in name]
