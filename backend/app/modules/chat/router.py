from collections import defaultdict
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Query, WebSocket, WebSocketDisconnect, status
from jwt import PyJWTError
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.responses import ok_response
from app.core.security import decode_token
from app.models.auth import User
from app.models.communication import Conversation, ConversationParticipant, Message
from app.models.participation import RideParticipant
from app.models.ride import Ride
from app.modules.auth.dependencies import get_current_user

router = APIRouter(tags=["Chat & WebSockets"])


class ConnectionManager:
    def __init__(self) -> None:
        self._rooms: dict[str, list[WebSocket]] = defaultdict(list)

    async def connect(self, room: str, ws: WebSocket) -> None:
        await ws.accept()
        self._rooms[room].append(ws)

    def disconnect(self, room: str, ws: WebSocket) -> None:
        if ws in self._rooms[room]:
            self._rooms[room].remove(ws)

    async def broadcast(self, room: str, event: dict) -> None:
        for ws in list(self._rooms[room]):
            try:
                await ws.send_json(event)
            except Exception:
                self.disconnect(room, ws)


ws_manager = ConnectionManager()


class SendMessageRequest(BaseModel):
    message_kind: Literal["TEXT", "QUICK_PICKUP"] = "TEXT"
    body: str = Field(min_length=1, max_length=1000)


def _is_authorized_for_ride_chat(db: Session, ride: Ride, user_id: str) -> bool:
    if ride.owner_id == user_id:
        return True
    participant = db.scalar(
        select(RideParticipant).where(
            RideParticipant.ride_id == ride.id,
            RideParticipant.user_id == user_id,
            RideParticipant.status.in_(["CONFIRMED", "BOARDED", "COMPLETED"]),
        )
    )
    return participant is not None


def _ensure_conversation_member(db: Session, conversation_id: str, user_id: str) -> ConversationParticipant:
    member = db.scalar(
        select(ConversationParticipant).where(
            ConversationParticipant.conversation_id == conversation_id,
            ConversationParticipant.user_id == user_id,
        )
    )
    if not member:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Not a participant in this conversation")
    return member


@router.post("/conversations/ride/{ride_id}")
def get_or_create_ride_conversation(
    ride_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    ride = db.get(Ride, ride_id)
    if not ride or ride.deleted_at is not None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Ride not found")
    if not _is_authorized_for_ride_chat(db, ride, current_user.id):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Confirmed ride participants only")

    conv = db.scalar(
        select(Conversation).where(Conversation.ride_id == ride_id, Conversation.conversation_type == "RIDE_GROUP")
    )
    if not conv:
        conv = Conversation(ride_id=ride_id, conversation_type="RIDE_GROUP")
        db.add(conv)
        db.flush()

    # Sync owner & confirmed participants into conversation_participants
    confirmed_ids = {ride.owner_id}
    parts = db.scalars(
        select(RideParticipant).where(
            RideParticipant.ride_id == ride_id,
            RideParticipant.status.in_(["CONFIRMED", "BOARDED", "COMPLETED"]),
        )
    ).all()
    for p in parts:
        confirmed_ids.add(p.user_id)

    for uid in confirmed_ids:
        exists = db.scalar(
            select(ConversationParticipant).where(
                ConversationParticipant.conversation_id == conv.id,
                ConversationParticipant.user_id == uid,
            )
        )
        if not exists:
            db.add(ConversationParticipant(conversation_id=conv.id, user_id=uid))

    db.commit()
    db.refresh(conv)
    return ok_response("Ride conversation ready", data={"id": conv.id, "ride_id": conv.ride_id})


@router.get("/conversations/{conversation_id}/messages")
def list_messages(
    conversation_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    _ensure_conversation_member(db, conversation_id, current_user.id)
    rows = db.scalars(
        select(Message)
        .where(Message.conversation_id == conversation_id, Message.deleted_at.is_(None))
        .order_by(Message.created_at.asc())
        .limit(100)
    ).all()
    data = [
        {
            "id": m.id,
            "sender_id": m.sender_id,
            "message_kind": m.message_kind,
            "body": m.body,
            "created_at": m.created_at.isoformat(),
        }
        for m in rows
    ]
    return ok_response("Messages retrieved", data=data)


@router.post("/conversations/{conversation_id}/messages", status_code=status.HTTP_201_CREATED)
async def send_message(
    conversation_id: str,
    payload: SendMessageRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    _ensure_conversation_member(db, conversation_id, current_user.id)
    msg = Message(
        conversation_id=conversation_id,
        sender_id=current_user.id,
        message_kind=payload.message_kind,
        body=payload.body.strip(),
    )
    db.add(msg)
    db.commit()
    db.refresh(msg)

    event_data = {
        "event_type": "message.new",
        "payload": {
            "id": msg.id,
            "conversation_id": conversation_id,
            "sender_id": msg.sender_id,
            "message_kind": msg.message_kind,
            "body": msg.body,
            "created_at": msg.created_at.isoformat(),
        },
    }
    await ws_manager.broadcast(f"conv:{conversation_id}", event_data)
    return ok_response("Message sent", data=event_data["payload"])


@router.websocket("/ws/conversations/{conversation_id}")
async def conversation_websocket(
    ws: WebSocket,
    conversation_id: str,
    token: str = Query(default=""),
    db: Session = Depends(get_db),
):
    if not token:
        await ws.close(code=4001)
        return
    try:
        payload = decode_token(token)
        user_id = payload.get("sub")
        if payload.get("type") != "access" or not user_id:
            await ws.close(code=4001)
            return
    except PyJWTError:
        await ws.close(code=4001)
        return

    member = db.scalar(
        select(ConversationParticipant).where(
            ConversationParticipant.conversation_id == conversation_id,
            ConversationParticipant.user_id == user_id,
        )
    )
    if not member:
        await ws.close(code=4003)
        return

    room = f"conv:{conversation_id}"
    await ws_manager.connect(room, ws)
    await ws.send_json({"event_type": "connection.authenticated", "payload": {"conversation_id": conversation_id}})
    try:
        while True:
            incoming = await ws.receive_json()
            ev_type = incoming.get("event_type")
            if ev_type in ("typing.started", "typing.stopped"):
                await ws_manager.broadcast(
                    room, {"event_type": ev_type, "payload": {"conversation_id": conversation_id, "user_id": user_id}}
                )
    except WebSocketDisconnect:
        ws_manager.disconnect(room, ws)
