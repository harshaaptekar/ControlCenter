from control_center.shared.security.api_keys import ApiKeyHasher


def test_generated_key_shape() -> None:
    key = ApiKeyHasher("pepper").generate()
    assert key.plaintext.startswith("cc_")
    assert len(key.plaintext) == 46  # "cc_" + 43 url-safe chars (256 bits)
    assert key.display_prefix == key.plaintext[:10]
    assert len(key.hash) == 64 and key.plaintext not in key.hash


def test_keys_are_unique() -> None:
    hasher = ApiKeyHasher("pepper")
    assert len({hasher.generate().plaintext for _ in range(1000)}) == 1000


def test_hash_is_stable_and_depends_on_pepper() -> None:
    a, b = ApiKeyHasher("pepper-a"), ApiKeyHasher("pepper-b")
    assert a.hash("cc_same") == a.hash("cc_same")
    assert a.hash("cc_same") != b.hash("cc_same")  # a leaked DB is useless without the pepper


def test_shape_check() -> None:
    assert ApiKeyHasher.looks_valid(ApiKeyHasher("p").generate().plaintext)
    assert not ApiKeyHasher.looks_valid("sk-openai-style-key-xxxxxxxx")
    assert not ApiKeyHasher.looks_valid("cc_short")
