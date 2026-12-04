from agent_readback.redact import redact


def test_redacts_emails_phones_and_tokens_in_strings():
    s = ("mail a.b+c@example.co.uk call +1 (415) 555-0100 or 415-555-0199 "
         "key sk-abcdefghijklmnopqrstu gh ghp_abcdefghijklmnopqrstuvwxyz12 "
         "id AKIAABCDEFGHIJKLMNOP auth Bearer abc.def-123456")
    out = redact(s)
    for leaked in ("a.b+c@example.co.uk", "555-0100", "555-0199", "sk-abc",
                   "ghp_", "AKIA", "abc.def-123456"):
        assert leaked not in out
    assert "[EMAIL]" in out and "[PHONE]" in out and "[SECRET]" in out


def test_keeps_dates_hashes_and_numbers():
    h = "a" * 64
    assert redact("2026-12-01T02:00:00Z") == "2026-12-01T02:00:00Z"
    assert redact(h) == h
    assert redact(12345678901) == 12345678901


def test_redacts_values_under_secret_keys_recursively():
    obj = {"headers": {"Authorization": "x", "X-Api-Key": "y", "Accept": "json"},
           "rows": [{"password": "hunter2", "name": "Ann"}]}
    out = redact(obj)
    assert out["headers"] == {"Authorization": "[REDACTED]", "X-Api-Key": "[REDACTED]",
                              "Accept": "json"}
    assert out["rows"][0] == {"password": "[REDACTED]", "name": "Ann"}
    assert obj["rows"][0]["password"] == "hunter2"  # input not mutated


def test_redacts_diff_entries_for_secret_keys():
    out = redact([{"key": "api_token", "intended": "aaa", "observed": "bbb"}])
    assert out == [{"key": "api_token", "intended": "[REDACTED]", "observed": "[REDACTED]"}]


def test_redacts_secret_query_params_and_keeps_others():
    out = redact("https://api.x.com/o?access_token=abc123&id=7&key=AIzaXYZ&sig=s1")
    assert out == "https://api.x.com/o?access_token=[REDACTED]&id=7&key=[REDACTED]&sig=[REDACTED]"


def test_long_word_runs_redact_in_linear_time():
    import time
    t = time.monotonic()
    redact("a" * 200_000)
    assert time.monotonic() - t < 1
