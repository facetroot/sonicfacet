from datetime import UTC, datetime, timedelta, timezone

import pytest
from pydantic import ValidationError as PydanticValidationError

from sonicfacet.domain.feedback import (
    ContextDraft,
    FeedbackDraft,
    FeedbackKind,
    OverrideDirection,
    OverrideDraft,
    OverrideTarget,
    UserContext,
    UserFeedback,
)
from sonicfacet.feedback import (
    ContextStore,
    FeedbackStore,
    create_context,
    create_feedback,
)

CREATED = datetime(2026, 1, 10, 12, 0, tzinfo=UTC)


class FakeDeclarationStore(ContextStore, FeedbackStore):
    def __init__(self) -> None:
        self.next_context_id = 1
        self.next_feedback_id = 1

    def insert_context(
        self,
        draft: ContextDraft,
        *,
        normalized_name: str,
        created_at: datetime,
    ) -> UserContext:
        context = UserContext(
            context_id=self.next_context_id,
            name=draft.name,
            normalized_name=normalized_name,
            description=draft.description,
            created_at_utc=created_at,
        )
        self.next_context_id += 1
        return context

    def insert_feedback(
        self,
        draft: FeedbackDraft,
        *,
        normalized_artist: str,
        normalized_track: str | None,
        created_at: datetime,
    ) -> UserFeedback:
        feedback = UserFeedback(
            feedback_id=self.next_feedback_id,
            target_type=draft.target_type,
            kind=draft.kind,
            artist=draft.artist,
            track=draft.track,
            tags=draft.tags,
            note=draft.note,
            context_id=draft.context_id,
            normalized_artist=normalized_artist,
            normalized_track=normalized_track,
            created_at_utc=created_at,
        )
        self.next_feedback_id += 1
        return feedback


def test_override_context_id_validation() -> None:
    draft = OverrideDraft(
        target_type=OverrideTarget.ARTIST,
        direction=OverrideDirection.AFFINITY,
        artist="Alpha",
    )
    assert draft.context_id is None
    scoped = OverrideDraft(
        target_type=OverrideTarget.ARTIST,
        direction=OverrideDirection.AFFINITY,
        artist="Alpha",
        context_id=2,
    )
    assert scoped.context_id == 2
    with pytest.raises(PydanticValidationError):
        OverrideDraft(
            target_type=OverrideTarget.ARTIST,
            direction=OverrideDirection.AFFINITY,
            artist="Alpha",
            context_id=0,
        )


def test_context_draft_validation() -> None:
    draft = ContextDraft(name="  Late Night  ", description="  after hours  ")
    assert draft.name == "Late Night"
    assert draft.description == "after hours"
    assert ContextDraft(name="Focus", description="   ").description is None
    with pytest.raises(PydanticValidationError):
        ContextDraft(name="   ")


def test_user_context_requires_aware_utc() -> None:
    with pytest.raises(PydanticValidationError):
        UserContext(
            context_id=1,
            name="Focus",
            normalized_name="focus",
            created_at_utc=datetime(2026, 1, 10, 12, 0),
        )
    offset = timezone(timedelta(hours=-3))
    context = UserContext(
        context_id=1,
        name="Focus",
        normalized_name="focus",
        created_at_utc=datetime(2026, 1, 10, 9, 0, tzinfo=offset),
        retracted_at_utc=datetime(2026, 1, 11, 9, 0, tzinfo=offset),
    )
    assert context.created_at_utc == datetime(2026, 1, 10, 12, 0, tzinfo=UTC)
    assert context.retracted_at_utc == datetime(2026, 1, 11, 12, 0, tzinfo=UTC)
    assert context.is_active is False
    with pytest.raises(PydanticValidationError):
        UserContext(
            context_id=1,
            name="Focus",
            normalized_name="focus",
            created_at_utc=CREATED,
            context_id_extra=1,  # type: ignore[call-arg]
        )


def test_feedback_draft_target_rules() -> None:
    with pytest.raises(PydanticValidationError):
        FeedbackDraft(
            target_type=OverrideTarget.TRACK,
            kind=FeedbackKind.REVISIT,
            artist="Alpha",
        )
    with pytest.raises(PydanticValidationError):
        FeedbackDraft(
            target_type=OverrideTarget.ARTIST,
            kind=FeedbackKind.REVISIT,
            artist="Alpha",
            track="Song",
        )
    with pytest.raises(PydanticValidationError):
        FeedbackDraft(
            target_type=OverrideTarget.ARTIST,
            kind=FeedbackKind.AVOID,
            artist="   ",
        )
    track = FeedbackDraft(
        target_type=OverrideTarget.TRACK,
        kind=FeedbackKind.AVOID,
        artist=" Alpha ",
        track=" Song ",
    )
    assert track.artist == "Alpha"
    assert track.track == "Song"
    assert track.context_id is None


def test_feedback_draft_note_tag_requires_tag_or_note() -> None:
    with pytest.raises(PydanticValidationError):
        FeedbackDraft(
            target_type=OverrideTarget.ARTIST,
            kind=FeedbackKind.NOTE_TAG,
            artist="Alpha",
        )
    with pytest.raises(PydanticValidationError):
        FeedbackDraft(
            target_type=OverrideTarget.ARTIST,
            kind=FeedbackKind.NOTE_TAG,
            artist="Alpha",
            note="   ",
        )
    with_tag = FeedbackDraft(
        target_type=OverrideTarget.ARTIST,
        kind=FeedbackKind.NOTE_TAG,
        artist="Alpha",
        tags=("Late-night",),
    )
    assert with_tag.tags == ("Late-night",)
    with_note = FeedbackDraft(
        target_type=OverrideTarget.ARTIST,
        kind=FeedbackKind.NOTE_TAG,
        artist="Alpha",
        note="  saw live  ",
    )
    assert with_note.note == "saw live"


def test_feedback_draft_tags_note_and_context_id() -> None:
    draft = FeedbackDraft(
        target_type=OverrideTarget.ARTIST,
        kind=FeedbackKind.PREFERENCE_SHIFT,
        artist="Alpha",
        tags=("  Road Trip ", "road trip", "Evening", "EVENING", "Home"),
        note="  " + "x" * 500 + "  ",
        context_id=3,
    )
    assert draft.tags == ("Road Trip", "Evening", "Home")
    assert draft.note == "x" * 500
    assert draft.context_id == 3
    with pytest.raises(PydanticValidationError):
        FeedbackDraft(
            target_type=OverrideTarget.ARTIST,
            kind=FeedbackKind.NOTE_TAG,
            artist="Alpha",
            tags=("   ",),
        )
    with pytest.raises(PydanticValidationError):
        FeedbackDraft(
            target_type=OverrideTarget.ARTIST,
            kind=FeedbackKind.NOTE_TAG,
            artist="Alpha",
            note="x" * 501,
        )
    with pytest.raises(PydanticValidationError):
        FeedbackDraft(
            target_type=OverrideTarget.ARTIST,
            kind=FeedbackKind.REVISIT,
            artist="Alpha",
            context_id=0,
        )
    assert (
        FeedbackDraft(
            target_type=OverrideTarget.ARTIST,
            kind=FeedbackKind.REVISIT,
            artist="Alpha",
            note="   ",
        ).note
        is None
    )


def test_user_feedback_requires_aware_utc() -> None:
    with pytest.raises(PydanticValidationError):
        UserFeedback(
            feedback_id=1,
            target_type=OverrideTarget.ARTIST,
            kind=FeedbackKind.REVISIT,
            artist="Alpha",
            normalized_artist="alpha",
            created_at_utc=datetime(2026, 1, 10, 12, 0),
        )
    feedback = UserFeedback(
        feedback_id=1,
        target_type=OverrideTarget.ARTIST,
        kind=FeedbackKind.REVISIT,
        artist="Alpha",
        normalized_artist="alpha",
        created_at_utc=CREATED,
    )
    assert feedback.is_active is True


def test_create_context_normalizes_and_returns_record() -> None:
    store = FakeDeclarationStore()
    context = create_context(
        store,
        ContextDraft(name="  Late   Night "),
        created_at=datetime(2026, 1, 10, 9, 0, tzinfo=timezone(timedelta(hours=-3))),
    )
    assert context.context_id == 1
    assert context.name == "Late   Night"
    assert context.normalized_name == "late night"
    assert context.created_at_utc == CREATED
    assert context.is_active is True


def test_create_context_rejects_naive_timestamp() -> None:
    store = FakeDeclarationStore()
    with pytest.raises(ValueError, match="timezone-aware"):
        create_context(
            store,
            ContextDraft(name="Focus"),
            created_at=datetime(2026, 1, 10, 12, 0),
        )


def test_create_feedback_normalizes_and_returns_record() -> None:
    store = FakeDeclarationStore()
    feedback = create_feedback(
        store,
        FeedbackDraft(
            target_type=OverrideTarget.TRACK,
            kind=FeedbackKind.REVISIT,
            artist="  Alpha Band ",
            track="  Song  One ",
            tags=("Live",),
            context_id=4,
        ),
        created_at=CREATED,
    )
    assert feedback.feedback_id == 1
    assert feedback.artist == "Alpha Band"
    assert feedback.track == "Song  One"
    assert feedback.normalized_artist == "alpha band"
    assert feedback.normalized_track == "song one"
    assert feedback.context_id == 4
    assert feedback.created_at_utc == CREATED
    assert feedback.is_active is True


def test_create_feedback_rejects_naive_timestamp() -> None:
    store = FakeDeclarationStore()
    with pytest.raises(ValueError, match="timezone-aware"):
        create_feedback(
            store,
            FeedbackDraft(
                target_type=OverrideTarget.ARTIST,
                kind=FeedbackKind.AVOID,
                artist="Alpha",
            ),
            created_at=datetime(2026, 1, 10, 12, 0),
        )
