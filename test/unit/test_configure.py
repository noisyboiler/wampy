import logging

from mock import patch


def test_configure_logging(caplog):
    from wampy import configure_logging
    caplog.set_level(logging.INFO)
    configure_logging()

    assert 'logging configured' in caplog.text


def test_configure_gevent_async(caplog):
    from wampy import configure_async
    caplog.set_level(logging.INFO)
    configure_async()

    assert 'gevent monkey-patched your environment' in caplog.text


def test_configure_eventlet_async(caplog):
    from wampy import configure_async
    # don't really monkey-patch: the test process is already gevent-patched
    # and patching it with eventlet too breaks later tests (e.g. TLS).
    with patch('wampy.async_name', 'eventlet'), \
            patch('eventlet.monkey_patch') as monkey_patch:
        configure_async()

    monkey_patch.assert_called_once_with()
    assert 'eventlet monkey-patched your environment' in caplog.text
