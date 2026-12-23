import pytest

from webcamtuner.core.demo_backend import Demo
from webcamtuner.core.profile_manager import PRESETS, Profile, Profiles, preset


def test_round_trip(tmp_path):
    path = tmp_path / "profiles.json"
    db = Profiles(path)
    p = Profile("Call", "demo", {"brightness": 54})
    db.put(p)
    assert Profiles(path).items["Call"] == p
    with pytest.raises(ValueError):
        db.put(p)
    db.export("Call", tmp_path / "call.json")
    db.delete("Call")
    assert db.read_file(tmp_path / "call.json") == p
    db.put(p)
    db.put(Profile("Work", "demo", p.values), "Call")
    assert list(db.items) == ["Work"]


@pytest.mark.parametrize(
    "data",
    ["[]", '{"version":1,"name":"X","camera":"a","values":{"gain":"bad"}}', "not json"],
)
def test_bad_import(tmp_path, data):
    f = tmp_path / "bad.json"
    f.write_text(data)
    with pytest.raises(ValueError):
        Profiles(tmp_path / "store").read_file(f)


def test_presets():
    b = Demo()
    for cam in b.cameras:
        controls = b.read(cam)
        for name in PRESETS:
            changes = preset(name, controls)
            assert all(controls[k].valid(v) == v for k, v in changes.items())
        assert (
            preset("Warm", controls)["white_balance_temperature"]
            > preset("Cool", controls)["white_balance_temperature"]
        )
