"""Ride chat follows the current passenger list, not a list copied when the chat was opened."""

from datetime import UTC, datetime, timedelta

import pytest
from starlette.websockets import WebSocketDisconnect

from app.models.communication import Message


@pytest.fixture()
def chat(api):
    creator, rider = api.student("Asha Creator"), api.student("Ravi Rider")
    ride = api.ride(creator)["id"]
    api.join(creator, rider, ride)
    conversation = api.call("POST", f"/conversations/ride/{ride}", creator, 200)["id"]
    return creator, rider, ride, f"/conversations/{conversation}/messages", conversation


def test_leaving_a_ride_closes_its_chat(api, chat):
    creator, rider, ride, messages, conversation = chat
    api.call("GET", messages, rider, 200)
    socket = f"/api/v1/ws/conversations/{conversation}?token={rider.token}"

    with api.client.websocket_connect(socket) as ws:
        ws.receive_json()
        api.call("POST", f"/rides/{ride}/participants/leave", rider, 200)
        api.call("POST", messages, creator, 201, json={"body": "He has left"})
        with pytest.raises(WebSocketDisconnect):
            ws.receive_json()

    assert api.call("GET", messages, rider).status_code == 403
    assert api.call("POST", messages, rider, json={"body": "still here"}).status_code == 403
    with pytest.raises(WebSocketDisconnect):
        with api.client.websocket_connect(socket) as ws:
            ws.receive_json()


def test_passengers_can_still_talk_after_the_creator_cancels(api, chat):
    creator, rider, ride, messages, _ = chat
    api.call("POST", f"/rides/{ride}/cancel", creator, 200)
    api.call("POST", messages, rider, 201, json={"body": "Shall we book another cab?"})


def test_new_passenger_joins_an_open_chat(api, chat):
    creator, _, ride, messages, _ = chat
    newcomer = api.student("Meera Other")
    api.join(creator, newcomer, ride)
    api.call("GET", messages, newcomer, 200)


def test_long_chat_shows_the_newest_messages_and_can_page_back(api, chat):
    creator, rider, _, messages, conversation = chat
    start = datetime.now(UTC)
    with api.session() as db:
        db.add_all(
            Message(
                conversation_id=conversation,
                sender_id=creator.id,
                body=str(i),
                created_at=start + timedelta(seconds=i),
            )
            for i in range(105)
        )
        db.commit()
    newest = api.call("GET", messages, rider, 200)
    assert [m["body"] for m in newest] == [str(i) for i in range(5, 105)]
    older = api.call("GET", messages, rider, 200, params={"before": newest[0]["id"]})
    assert [m["body"] for m in older] == [str(i) for i in range(5)]
    assert newest[0]["sender"]["name"] == "Asha Creator"
