from app.terms import Terms, terms

DATA = {"moves": [{"name": "americana", "also": ["american lock", "keylock", "ude garami", "chave americana"]},
                  {"name": "half guard", "also": ["meia guarda"]},
                  {"name": "half butterfly", "also": []},
                  {"name": "butterfly guard", "also": ["butterfly"]}],
        "fix": {"sumegeshi": "sumi gaeshi", "monoplata": "omoplata"}}


def test_every_name_of_a_move():
    t = Terms(DATA)
    assert t.find("how do I finish the Keylock from mount") == ["americana"]
    assert set(t.names("chave americana")) == {"americana", "american lock", "keylock", "ude garami", "chave americana"}
    assert t.find("Meia-Guarda sweeps") == ["half guard"]


def test_longer_names_win():
    assert Terms(DATA).find("half butterfly sweep") == ["half butterfly"]


def test_fixes_whisper_spelling():
    t = Terms(DATA)
    assert t.fix("then the Sumegeshi into monoplata") == "then the Sumi gaeshi into omoplata"
    assert t.fix("nothing to fix here") == "nothing to fix here"


def test_real_list_loads():
    t = terms()
    assert "americana" in t.find("american lock") and "rear naked choke" in t.find("mata leao")
    assert "armbar" in t.find("chave de braco") and "side control" in t.find("cem quilos")
