from sonicfacet.ingestion.idempotency import compute_idempotency_key


def _key(**overrides: str | None) -> str:
    defaults: dict[str, str | None] = {
        "source": "canonical_json",
        "source_event_id": None,
        "raw_timestamp": "2026-01-01T10:00:00Z",
        "raw_artist": "Fixture Artist",
        "raw_track": "Fixture Song",
        "raw_album": None,
        "artist_mbid": None,
        "album_mbid": None,
        "track_mbid": None,
    }
    values = {**defaults, **overrides}
    assert isinstance(values["source"], str)
    assert isinstance(values["raw_timestamp"], str)
    assert isinstance(values["raw_artist"], str)
    assert isinstance(values["raw_track"], str)
    return compute_idempotency_key(
        source=values["source"],
        source_event_id=values["source_event_id"],
        raw_timestamp=values["raw_timestamp"],
        raw_artist=values["raw_artist"],
        raw_track=values["raw_track"],
        raw_album=values["raw_album"],
        artist_mbid=values["artist_mbid"],
        album_mbid=values["album_mbid"],
        track_mbid=values["track_mbid"],
    )


def test_key_is_deterministic() -> None:
    assert _key() == _key()
    assert len(_key()) == 64


def test_key_changes_with_identity_fields() -> None:
    assert _key() != _key(raw_timestamp="2026-01-01T10:01:00Z")


def test_key_changes_with_source() -> None:
    assert _key() != _key(source="generic_csv")
