"""Unit tests for password hashing used by API authentication."""

from src.auth.security import hash_password, verify_password


def test_password_hash_verifies_only_the_original_password() -> None:
    stored_hash = hash_password("correct horse battery staple")

    assert stored_hash != "correct horse battery staple"
    assert verify_password("correct horse battery staple", stored_hash)
    assert not verify_password("incorrect password", stored_hash)
