from enterprise_agent.security import hash_password, hash_token, verify_password


def test_password_hash_round_trip() -> None:
    hashed = hash_password("DemoPass123!")
    assert hashed != "DemoPass123!"
    assert verify_password("DemoPass123!", hashed)
    assert not verify_password("wrong-password", hashed)


def test_token_hash_is_stable_and_not_plaintext() -> None:
    assert hash_token("secret") == hash_token("secret")
    assert hash_token("secret") != "secret"
