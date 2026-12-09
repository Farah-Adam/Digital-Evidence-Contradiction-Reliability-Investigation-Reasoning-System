from app.core.security import (
    generate_session_token,
    hash_password,
    hash_session_token,
    verify_password,
)


def test_password_hash_round_trip() -> None:
    encoded = hash_password("a long enough passphrase")

    assert encoded.startswith("scrypt$")
    assert "a long enough passphrase" not in encoded
    assert verify_password("a long enough passphrase", encoded)
    assert not verify_password("a different passphrase", encoded)


def test_password_hashes_are_salted() -> None:
    assert hash_password("same password!!") != hash_password("same password!!")


def test_malformed_hash_never_verifies() -> None:
    assert not verify_password("anything", "")
    assert not verify_password("anything", "bcrypt$1$2$3$4$5")
    assert not verify_password("anything", "scrypt$x$y$z$not-base64$!!")


def test_session_tokens_are_random_and_hashed() -> None:
    first, second = generate_session_token(), generate_session_token()

    assert first != second
    assert len(first) >= 40
    assert hash_session_token(first) == hash_session_token(first)
    assert hash_session_token(first) != hash_session_token(second)
