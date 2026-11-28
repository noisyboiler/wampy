# This Source Code Form is subject to the terms of the Mozilla Public
# License, v. 2.0. If a copy of the MPL was not distributed with this
# file, You can obtain one at http://mozilla.org/MPL/2.0/.

import pytest
from mock import Mock

from wampy.auth import compute_wcs
from wampy.errors import WampyError
from wampy.messages import Challenge
from wampy.session import Session

SECRET = "prq7+YkJ1/KlW1X0YczMHw=="


def make_session(authmethods):
    # a Session without a network connection: only what answering a
    # CHALLENGE touches.
    session = Session.__new__(Session)
    session.roles = {'roles': {}, 'authmethods': authmethods}
    session.connection = Mock()
    session._managed_thread = Mock()
    return session


def challenge(auth_method):
    return Challenge(auth_method, {'challenge': '{"nonce": "abc"}'})


@pytest.fixture(autouse=True)
def secret(monkeypatch):
    monkeypatch.setenv('WAMPYSECRET', SECRET)


def assert_handshake_aborted(session):
    session.connection.disconnect.assert_called_once_with()
    session._managed_thread.kill.assert_called_once_with()


def test_ticket_challenge_is_refused_when_only_wampcra_offered():
    # a Router, or anyone impersonating one, must not be able to downgrade
    # the Client into sending its secret in plain text.
    session = make_session(authmethods=['wampcra'])

    with pytest.raises(WampyError) as exc_info:
        session._respond_to_challenge(challenge('ticket'))

    assert 'only offered' in str(exc_info.value)
    assert SECRET not in str(exc_info.value)
    assert_handshake_aborted(session)


def test_challenge_is_refused_when_nothing_offered():
    session = make_session(authmethods=None)

    with pytest.raises(WampyError):
        session._respond_to_challenge(challenge('wampcra'))

    assert_handshake_aborted(session)


def test_offered_but_unsupported_method_is_refused():
    session = make_session(authmethods=['cryptosign'])

    with pytest.raises(WampyError) as exc_info:
        session._respond_to_challenge(challenge('cryptosign'))

    assert 'not supported' in str(exc_info.value)
    assert_handshake_aborted(session)


def test_ticket_challenge_is_answered_when_offered():
    session = make_session(authmethods=['ticket'])

    message = session._respond_to_challenge(challenge('ticket'))

    assert message.signature == SECRET
    session.connection.disconnect.assert_not_called()


def test_wampcra_challenge_is_answered_when_offered():
    session = make_session(authmethods=['anonymous', 'wampcra'])

    message = session._respond_to_challenge(challenge('wampcra'))

    expected = compute_wcs(SECRET, '{"nonce": "abc"}').decode('utf-8')
    assert message.signature == expected
    session.connection.disconnect.assert_not_called()


def test_missing_secret_aborts_handshake(monkeypatch):
    monkeypatch.delenv('WAMPYSECRET')
    session = make_session(authmethods=['wampcra'])

    with pytest.raises(WampyError) as exc_info:
        session._respond_to_challenge(challenge('wampcra'))

    assert 'WAMPYSECRET' in str(exc_info.value)
    assert_handshake_aborted(session)
