"""Uwagi i pomysły użytkowników (kafelki) – lekarze i administratorzy, bez pacjentów.

Każdy widzi i edytuje swoje kafelki (tytuł, treść, priorytet 1–5: drobny, niski, średni, wysoki,
krytyczny). Administrator widzi kafelki wszystkich z filtrem po autorze i priorytecie;
cudzych kafelków nie edytuje (może je usunąć, np. gdy pomysł został wdrożony). Administrator
może wyłączyć zakładkę poszczególnym lekarzom (`feedback_access`) – ich kafelki zostają w bazie
i nadal są widoczne dla administratora.
"""

from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import func
from sqlmodel import col, select
from sqlmodel.ext.asyncio.session import AsyncSession

from ..auth import CurrentAdmin, CurrentDoctor, SessionDep
from ..database import FeedbackAccess, FeedbackNote, Role, User, utcnow
from .schemas import (
    FeedbackAccessIn,
    FeedbackAccessOut,
    FeedbackAuthorOut,
    FeedbackNoteIn,
    FeedbackNoteOut,
    FeedbackNotePatch,
    FeedbackUserAccessOut,
)

router = APIRouter(tags=["feedback"])

DISABLED_MESSAGE = "Zakładka „Uwagi” została wyłączona dla Twojego konta przez administratora"


async def has_access(session: AsyncSession, user: User) -> bool:
    if user.role == Role.ADMIN.value:
        return True
    row = await session.get(FeedbackAccess, user.id)
    return row is None or row.enabled


async def _require_access(session: SessionDep, user: CurrentDoctor) -> User:
    if not await has_access(session, user):
        raise HTTPException(status.HTTP_403_FORBIDDEN, DISABLED_MESSAGE)
    return user


FeedbackUser = Annotated[User, Depends(_require_access)]


def _out(note: FeedbackNote, author: User, viewer: User) -> FeedbackNoteOut:
    return FeedbackNoteOut(
        id=note.id,  # type: ignore[arg-type]
        user_id=note.user_id,
        author_name=author.full_name,
        author_email=author.email,
        title=note.title,
        content=note.content,
        priority=note.priority,
        created_at=note.created_at,
        updated_at=note.updated_at,
        mine=note.user_id == viewer.id,
    )


async def _list(
    session: AsyncSession,
    viewer: User,
    user_id: int | None = None,
    priority: int | None = None,
) -> list[FeedbackNoteOut]:
    query = (
        select(FeedbackNote, User)
        .join(User, col(User.id) == FeedbackNote.user_id)
        .order_by(col(FeedbackNote.priority).desc(), col(FeedbackNote.created_at).desc())
    )
    if user_id is not None:
        query = query.where(FeedbackNote.user_id == user_id)
    if priority is not None:
        query = query.where(FeedbackNote.priority == priority)
    rows = await session.exec(query)
    return [_out(note, author, viewer) for note, author in rows.all()]


async def _own(session: AsyncSession, note_id: int, user: User) -> FeedbackNote:
    note = await session.get(FeedbackNote, note_id)
    if note is None or note.user_id != user.id:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Nie znaleziono kafelka")
    return note


@router.get("/feedback/access", response_model=FeedbackAccessOut)
async def my_access(session: SessionDep, user: CurrentDoctor) -> FeedbackAccessOut:
    """Czy zakładka „Uwagi” jest dostępna (menu ukrywa link, gdy wyłączona)."""
    return FeedbackAccessOut(enabled=await has_access(session, user))


@router.get("/feedback", response_model=list[FeedbackNoteOut])
async def my_notes(session: SessionDep, user: FeedbackUser) -> list[FeedbackNoteOut]:
    return await _list(session, user, user_id=user.id)


@router.post("/feedback", response_model=FeedbackNoteOut, status_code=status.HTTP_201_CREATED)
async def create_note(
    body: FeedbackNoteIn, session: SessionDep, user: FeedbackUser
) -> FeedbackNoteOut:
    note = FeedbackNote(
        user_id=user.id,  # type: ignore[arg-type]
        title=body.title.strip(),
        content=body.content.strip(),
        priority=body.priority,
    )
    session.add(note)
    await session.commit()
    await session.refresh(note)
    return _out(note, user, user)


@router.patch("/feedback/{note_id}", response_model=FeedbackNoteOut)
async def update_note(
    note_id: int, body: FeedbackNotePatch, session: SessionDep, user: FeedbackUser
) -> FeedbackNoteOut:
    note = await _own(session, note_id, user)
    if body.title is not None:
        note.title = body.title.strip()
    if body.content is not None:
        note.content = body.content.strip()
    if body.priority is not None:
        note.priority = body.priority
    note.updated_at = utcnow()
    session.add(note)
    await session.commit()
    await session.refresh(note)
    return _out(note, user, user)


@router.delete("/feedback/{note_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_note(note_id: int, session: SessionDep, user: FeedbackUser) -> None:
    note = await session.get(FeedbackNote, note_id)
    if note is None or (note.user_id != user.id and user.role != Role.ADMIN.value):
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Nie znaleziono kafelka")
    await session.delete(note)
    await session.commit()


# --- administrator ----------------------------------------------------------------------------


@router.get("/admin/feedback", response_model=list[FeedbackNoteOut])
async def all_notes(
    session: SessionDep,
    admin: CurrentAdmin,
    user_id: int | None = None,
    priority: int | None = None,
) -> list[FeedbackNoteOut]:
    """Kafelki wszystkich użytkowników; filtr po autorze i/lub priorytecie."""
    return await _list(session, admin, user_id=user_id, priority=priority)


@router.get("/admin/feedback/authors", response_model=list[FeedbackAuthorOut])
async def authors(session: SessionDep, admin: CurrentAdmin) -> list[FeedbackAuthorOut]:
    """Autorzy kafelków (do filtra) z liczbą uwag."""
    rows = await session.exec(
        select(User.id, User.full_name, User.email, func.count(col(FeedbackNote.id)))
        .join(FeedbackNote, col(FeedbackNote.user_id) == User.id)
        .group_by(col(User.id), col(User.full_name), col(User.email))
        .order_by(col(User.full_name))
    )
    return [
        FeedbackAuthorOut(user_id=uid, full_name=name, email=email, count=count)
        for uid, name, email, count in rows.all()
    ]


@router.get("/admin/feedback/access", response_model=list[FeedbackUserAccessOut])
async def access_list(session: SessionDep, admin: CurrentAdmin) -> list[FeedbackUserAccessOut]:
    """Lekarze z informacją, czy mają zakładkę „Uwagi”, i liczbą ich kafelków."""
    doctors = (
        await session.exec(
            select(User).where(User.role == Role.DOCTOR.value).order_by(col(User.full_name))
        )
    ).all()
    disabled = {
        row.user_id
        for row in (
            await session.exec(select(FeedbackAccess).where(col(FeedbackAccess.enabled).is_(False)))
        ).all()
    }
    counts = dict(
        (
            await session.exec(
                select(FeedbackNote.user_id, func.count(col(FeedbackNote.id))).group_by(
                    col(FeedbackNote.user_id)
                )
            )
        ).all()
    )
    return [
        FeedbackUserAccessOut(
            user_id=d.id,  # type: ignore[arg-type]
            full_name=d.full_name,
            email=d.email,
            enabled=d.id not in disabled,
            count=counts.get(d.id, 0),  # type: ignore[arg-type]
        )
        for d in doctors
    ]


@router.put("/admin/feedback/access/{user_id}", response_model=FeedbackAccessOut)
async def set_access(
    user_id: int, body: FeedbackAccessIn, session: SessionDep, admin: CurrentAdmin
) -> FeedbackAccessOut:
    """Włącza / wyłącza zakładkę „Uwagi” lekarzowi (kafelki zostają zachowane)."""
    user = await session.get(User, user_id)
    if user is None or user.role != Role.DOCTOR.value:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Nie znaleziono lekarza")
    row = await session.get(FeedbackAccess, user_id) or FeedbackAccess(user_id=user_id)
    row.enabled = body.enabled
    row.updated_at = utcnow()
    row.updated_by = admin.id
    session.add(row)
    await session.commit()
    return FeedbackAccessOut(enabled=row.enabled)
