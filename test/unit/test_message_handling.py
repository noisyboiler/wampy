# This Source Code Form is subject to the terms of the Mozilla Public
# License, v. 2.0. If a copy of the MPL was not distributed with this
# file, You can obtain one at http://mozilla.org/MPL/2.0/.

import pytest
from mock import Mock

from wampy.backends import async_adapter
from wampy.errors import WampyTimeOutError
from wampy.message_handler import MessageHandler
from wampy.messages import Error, Goodbye, Invocation, Result, Yield
from wampy.session import Session


def make_session(call_timeout=0.3):
    # a Session without a network connection: only the parts used for
    # receiving messages.
    session = Session.__new__(Session)
    session.call_timeout = call_timeout
    session._message_queue = async_adapter.queue()
    session._pending_responses = {}
    session._abandoned_request_ids = set()
    session.send_message = Mock()
    return session


def result(request_id, value):
    return Result(request_id, {}, [value])


class TestRecvMessage:

    def test_sessions_do_not_share_a_queue(self):
        assert async_adapter.queue() is not async_adapter.queue()

    def test_returns_matching_response(self):
        session = make_session()
        session._message_queue.put(result(1, 'one'))

        assert session.recv_message(source_request_id=1).value == 'one'

    def test_late_response_to_timed_out_call_is_dropped(self):
        session = make_session()

        with pytest.raises(WampyTimeOutError):
            session.recv_message(source_request_id=1)
        # the Call was cancelled
        assert session.send_message.call_args[0][0].request_id == 1

        session._message_queue.put(result(1, 'stale'))
        session._message_queue.put(result(2, 'fresh'))

        assert session.recv_message(source_request_id=2).value == 'fresh'

    def test_response_for_another_waiter_is_kept_for_it(self):
        session = make_session()
        session._message_queue.put(result(2, 'two'))
        session._message_queue.put(result(1, 'one'))

        assert session.recv_message(source_request_id=1).value == 'one'
        assert session.recv_message(source_request_id=2).value == 'two'

    def test_concurrent_waiters_each_get_their_own_response(self):
        session = make_session(call_timeout=2)

        waiter_1 = async_adapter.spawn(
            session.recv_message, source_request_id=1)
        waiter_2 = async_adapter.spawn(
            session.recv_message, source_request_id=2)
        async_adapter.sleep()

        session._message_queue.put(result(2, 'two'))
        session._message_queue.put(result(1, 'one'))

        assert waiter_1.get().value == 'one'
        assert waiter_2.get().value == 'two'

    def test_message_without_request_id_is_returned_to_call_waiter(self):
        # e.g. the Router ending the Session mid-Call
        session = make_session()
        session._message_queue.put(Goodbye())

        message = session.recv_message(source_request_id=1)

        assert message.WAMP_CODE == Goodbye.WAMP_CODE

    def test_error_for_call_is_returned(self):
        session = make_session()
        session._message_queue.put(
            Error(request_type=48, request_id=1, error='wamp.error.boom'))

        message = session.recv_message(source_request_id=1)

        assert message.WAMP_CODE == Error.WAMP_CODE


class TestProcessResult:

    def make_handler(self):
        client = Mock()
        client._session.session_id = 123
        client._session.registration_map = {99: 'do_thing'}
        return MessageHandler(client=client), client._session

    def test_failed_invocation_sends_only_an_error(self):
        handler, session = self.make_handler()
        invocation = Invocation(1, 99, {}, [1], {})

        handler.process_result(invocation, None, exc=ValueError('nope'))

        sent = [call[0][0] for call in session.send_message.call_args_list]
        assert [type(message) for message in sent] == [Error]
        assert sent[0].request_id == 1

    def test_successful_invocation_sends_a_yield(self):
        handler, session = self.make_handler()
        invocation = Invocation(1, 99, {}, [1], {})

        handler.process_result(invocation, 'done')

        sent = [call[0][0] for call in session.send_message.call_args_list]
        assert [type(message) for message in sent] == [Yield]
