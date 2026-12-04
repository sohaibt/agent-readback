import json

from agent_readback.cli import main


def write(path, obj):
    path.write_text(json.dumps(obj))
    return str(path)


def test_check_verified_exits_0_and_logs(tmp_path, capsys):
    f = tmp_path / "out.txt"
    f.write_text("hi")
    spec = write(tmp_path / "spec.json",
                 {"target": {"type": "file", "path": str(f)}, "intended": {"content": "hi"}})
    log = tmp_path / "r.jsonl"
    assert main(["check", spec, "--log", str(log)]) == 0
    assert "verified" in capsys.readouterr().out
    assert json.loads(log.read_text())["outcome"] == "verified"


def test_check_list_with_mismatch_exits_1(tmp_path):
    f = tmp_path / "out.txt"
    f.write_text("hi")
    t = {"type": "file", "path": str(f)}
    spec = write(tmp_path / "spec.json", {"checks": [
        {"target": t, "intended": {"content": "hi"}},
        {"target": t, "intended": {"content": "bye"}},
    ]})
    assert main(["check", spec, "--log", str(tmp_path / "r.jsonl")]) == 1


def test_check_timeout_exits_1(tmp_path):
    spec = write(tmp_path / "spec.json", [
        {"target": {"type": "file", "path": str(tmp_path / "never")},
         "intended": {"exists": True}, "deadline": 0.05, "interval": 0.01}])
    log = tmp_path / "r.jsonl"
    assert main(["check", spec, "--log", str(log)]) == 1
    assert json.loads(log.read_text())["outcome"] == "timeout"


def test_check_unknown_only_exits_2(tmp_path):
    spec = write(tmp_path / "spec.json", {"target": {"type": "gmail"}, "intended": {"a": 1}})
    assert main(["check", spec, "--log", str(tmp_path / "r.jsonl")]) == 2


def test_check_bad_spec_exits_2(tmp_path, capsys):
    p = tmp_path / "spec.json"
    p.write_text("{nope")
    assert main(["check", str(p)]) == 2
    assert "spec" in capsys.readouterr().err
    p.write_text(json.dumps({"target": {"type": "file"}}))
    assert main(["check", str(p)]) == 2


def test_show_summarises_and_sets_exit_code(tmp_path, capsys):
    f = tmp_path / "out.txt"
    f.write_text("hi")
    log = tmp_path / "r.jsonl"
    spec = write(tmp_path / "spec.json", [
        {"target": {"type": "file", "path": str(f)}, "intended": {"content": "hi"}},
        {"target": {"type": "file", "path": str(f)}, "intended": {"content": "x"}},
    ])
    main(["check", spec, "--log", str(log)])
    capsys.readouterr()
    assert main(["show", str(log)]) == 1
    out = capsys.readouterr().out
    assert "OUTCOME" in out and "verified" in out and "mismatch" in out
    assert "1 verified" in out and "1 mismatch" in out


def test_show_all_verified_exits_0_and_flags_bad_lines(tmp_path, capsys):
    f = tmp_path / "out.txt"
    f.write_text("hi")
    log = tmp_path / "r.jsonl"
    spec = write(tmp_path / "spec.json",
                 {"target": {"type": "file", "path": str(f)}, "intended": {"content": "hi"}})
    main(["check", spec, "--log", str(log)])
    assert main(["show", str(log)]) == 0
    with log.open("a") as fh:
        fh.write("garbage\n")
    assert main(["show", str(log)]) == 2
    assert "line 2" in capsys.readouterr().err


def test_check_bad_deadline_exits_2(tmp_path, capsys):
    spec = write(tmp_path / "spec.json", {"target": {"type": "file", "path": "x"},
                                          "intended": {"exists": True}, "deadline": "5"})
    assert main(["check", spec, "--log", str(tmp_path / "r.jsonl")]) == 2
    assert "deadline" in capsys.readouterr().err


def test_show_empty_log_exits_2(tmp_path):
    log = tmp_path / "r.jsonl"
    log.write_text("")
    assert main(["show", str(log)]) == 2
