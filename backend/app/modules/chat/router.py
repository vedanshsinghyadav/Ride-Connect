from collections import defaultdict
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Query, WebSocket, WebSocketDisconnect, status
from jwt import PyJWTError
from pydantic import BaseModel, Field
from sqlalchemy import and_, or_, select
from sqlalchemy.orm import Session, joinedload

from app.core.clock import iso
from app.core.database import get_db
from app.core.responses import ok_response
from app.core.security import decode_token
from app.models.auth import User
from app.models.communication import Conversation, ConversationParticipant, Message
from app.models.participation import RideParticipant
from app.models.ride import Ride
from app.modules.auth.dependencies import get_current_user
from app.modules.auth.profiles import public_profile
from app.modules.rides.service import CHAT_PARTICIPANT, get_ride

router = APIRouter(tags=["Chat & WebSockets"])


class ConnectionManager:
    def __init__(self) -> None:
        self._rooms: dict[str, list[tuple[str, WebSocket]]] = defaultdict(list)

    async def connect(self, room: str, user_id: str, ws: WebSocket) -> None:
        await ws.accept()
        self._rooms[room].append((user_id, ws))

    def disconnect(self, room: str, ws: WebSocket) -> None:
        remaining = [entry for entry in self._rooms.get(room, []) if entry[1] is not ws]
        if remaining:
            self._rooms[room] = remaining
        else:
            self._rooms.pop(room, None)

    async def broadcast(self, room: str, event: dict, members: set[str]) -> None:
        """Send to current members, and close the connection of anyone who no longer is one."""
        for user_id, ws in list(self._rooms.get(room, [])):
            try:
                if user_id in members:
                    await ws.send_json(event)
                else:
                    self.disconnect(room, ws)
                    await ws.close(code=4003)
            except Exception:
                self.disconnect(room, ws)


ws_manager = ConnectionManager()


class SendMessageRequest(BaseModel):
    message_kind: Literal["TEXT", "QUICK_PICKUP"] = "TEXT"
    body: str = Field(min_length=1, max_length=1000)


def _ride_chat_members(db: Session, ride: Ride) -> set[str]:
    passengers = select(RideParticipant.user_id).where(
        RideParticipant.ride_id == ride.id, RideParticipant.status.in_(CHAT_PARTICIPANT)
    )
    return {ride.owner_id, *db.scalars(passengers)}


def _conversation_members(db: Session, conversation_id: str) -> set[str]:
    """Who may use a conversation now. A ride's chat follows its passengers, so leaving the ride ends access."""
    conv = db.get(Conversation, conversation_id)
    if conv and conv.ride_id:
        ride = db.get(Ride, conv.ride_id)
        return _ride_chat_members(db, ride) if ride else set()
    members = select(ConversationParticipant.user_id).where(ConversationParticipant.conversation_id == conversation_id)
    return set(db.scalars(members))


def _require_member(db: Session, conversation_id: str, user_id: str) -> set[str]:
    members = _conversation_members(db, conversation_id)
    if user_id not in members:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Not a participant in this conversation")
    return members


def _serialize_message(msg: Message, viewer: User) -> dict:
    return {
        "id": msg.id,
        "conversation_id": msg.conversation_id,
        "sender_id": msg.sender_id,
        "sender": public_profile(msg.sender, viewer, same_ride=True),
        "message_kind": msg.message_kind,
        "body": msg.body,
        "created_at": iso(msg.created_at),
    }


@router.post("/conversations/ride/{ride_id}")
def get_or_create_ride_conversation(
    ride_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    # Locked so that two people opening the chat at once do not each create one.
    ride = get_ride(db, ride_id, lock=True)
    members = _ride_chat_members(db, ride)
    if current_user.id not in members:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Confirmed ride participants only")

    conv = db.scalar(
        select(Conversation).where(Conversation.ride_id == ride_id, Conversation.conversation_type == "RIDE_GROUP")
    )
    if not conv:
        conv = Conversation(ride_id=ride_id, conversation_type="RIDE_GROUP")
        db.add(conv)
        db.flush()

    listed = set(
        db.scalars(select(ConversationParticipant.user_id).where(ConversationParticipant.conversation_id == conv.id))
    )
    db.add_all(ConversationParticipant(conversation_id=conv.id, user_id=uid) for uid in members - listed)
    db.commit()
    db.refresh(conv)
    return ok_response("Ride conversation ready", data={"id": conv.id, "ride_id": conv.ride_id})


@router.get("/conversations/{conversation_id}/messages")
def list_messages(
    conversation_id: str,
    before: str | None = Query(default=None, description="A message id; returns the messages just before it"),
    limit: int = Query(default=100, ge=1, le=100),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """The newest messages, oldest first. Pass the first one's id as `before` to page back."""
    _require_member(db, conversation_id, current_user.id)
    stmt = select(Message).where(Message.conversation_id == conversation_id, Message.deleted_at.is_(None))
    if before:
        anchor = db.get(Message, before)
        if not anchor or anchor.conversation_id != conversation_id:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Message not found")
        stmt = stmt.where(
            or_(
                Message.created_at < anchor.created_at,
                and_(Message.created_at == anchor.created_at, Message.id < anchor.id),
            )
        )
    rows = db.scalars(
        stmt.options(joinedload(Message.sender).joinedload(User.profile))
        .order_by(Message.created_at.desc(), Message.id.desc())
        .limit(limit)
    ).all()
    return ok_response("Messages retrieved", data=[_serialize_message(m, current_user) for m in reversed(rows)])


@router.post("/conversations/{conversation_id}/messages", status_code=status.HTTP_201_CREATED)
async def send_message(
    conversation_id: str,
    payload: SendMessageRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    members = _require_member(db, conversation_id, current_user.id)
    msg = Message(
        conversation_id=conversation_id,
        sender_id=current_user.id,
        message_kind=payload.message_kind,
        body=payload.body.strip(),
    )
    db.add(msg)
    db.commit()
    db.refresh(msg)

    data = _serialize_message(msg, current_user)
    await ws_manager.broadcast(f"conv:{conversation_id}", {"event_type": "message.new", "payload": data}, members)
    return ok_response("Message sent", data=data)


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

    allowed = user_id in _conversation_members(db, conversation_id)
    # A chat stays open for hours. Give the database connection back instead of holding it all that time.
    db.close()
    if not allowed:
        await ws.close(code=4003)
        return

    room = f"conv:{conversation_id}"
    await ws_manager.connect(room, user_id, ws)
    try:
        await ws.send_json({"event_type": "connection.authenticated", "payload": {"conversation_id": conversation_id}})
        while True:
            incoming = await ws.receive_json()
            ev_type = incoming.get("event_type")
            if ev_type in ("typing.started", "typing.stopped"):
                members = _conversation_members(db, conversation_id)
                db.close()
                if user_id not in members:
                    await ws.close(code=4003)
                    return
                await ws_manager.broadcast(
                    room,
                    {"event_type": ev_type, "payload": {"conversation_id": conversation_id, "user_id": user_id}},
                    members,
                )
    except WebSocketDisconnect:
        pass
    finally:
        ws_manager.disconnect(room, ws)
