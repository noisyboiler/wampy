TLS/wss Support
===============

Your Router must be configured to use TLS. For an example see the `config`_ used by the test runner along with the `TLS Router`_ setup.

To connect a Client over TLS you must provide a connection URL using the ``wss`` protocol.

wampy verifies the Router's certificate, *including* that it was issued for the host in the URL, and requires TLS 1.2 or newer. By default the system's trusted CAs are used. If your Router uses a self-signed certificate or a private CA, pass that certificate (or CA bundle) as ``cert_path``.

::

    In [1]: from wampy.peers import Client

    In [2]: client = Client(url="wss://...", cert_path="./...")

.. note::
    The certificate must name the host you connect to in its subjectAltName. For example, a certificate issued for ``localhost`` is rejected when connecting to ``wss://127.0.0.1:...``.

.. _config: https://github.com/noisyboiler/wampy/blob/master/wampy/testing/configs/crossbar.config.ipv4.tls.json
.. _TLS Router: https://github.com/noisyboiler/wampy/blob/master/test/test_transports.py#L71
