from src.auth.security import hash_password, verify_password


def test_password_hashing():
    password = "Password123"
    hashed = hash_password(password)

    assert hashed != password


def test_correct_password():
    hashed = hash_password("Password123")

    assert verify_password("Password123", hashed)


def test_wrong_password():
    hashed = hash_password("Password123")

    assert not verify_password("Wrong123", hashed)


def test_different_hashes():
    first = hash_password("Password123")
    second = hash_password("Password123")

    assert first != second


def test_password_case_sensitive():
    hashed = hash_password("Password123")

    assert not verify_password("password123", hashed)


def test_empty_password():
    hashed = hash_password("Password123")

    assert not verify_password("", hashed)
