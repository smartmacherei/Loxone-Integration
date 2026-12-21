"""Weg 3: HA values as a virtual UDP input, only in the gateway program."""
import xml.etree.ElementTree as ET

import pytest

from test_udp_install import XML, module, with_scheme
from test_gateway_udp import CL, GATEWAY_OBJ, GW, document, prog

values = module("ha_values_program")

CAPTION = '<C Type="VirtualInCaption" V="178" U="18f7cbc0-0000-0004-ffffa13734b4be2f" Title="Virtuelle Eingaenge"/>'
SINGLE = XML.replace(b'  <C Type="LoggerOutCaption"', CAPTION.encode() + b'\n  <C Type="LoggerOutCaption"')
ENTRIES = [{"key": "sensor.pool", "title": "Pool", "digital": False},
           {"key": "binary_sensor.tor", "title": "Tor", "digital": True}]


def live(uuid, title, extra=""):
    return (f'<C Type="LoxLIVE" V="174" U="{uuid}" Title="{title}">'
            f'<C Type="LoggerOutCaption" V="174" U="{uuid[:-1]}9"/>'
            f'<C Type="VirtualInCaption" V="174" U="{uuid[:-1]}4" Title="Virtuelle Eingaenge"/>{extra}</C>')


FULL = document(live(GW, "Gateway", GATEWAY_OBJ), live(CL, "Client"), prog(GW, "Gateway"), prog(CL, "Client"))
PART_GW = document(live(GW, "Gateway", GATEWAY_OBJ), prog(GW, "Gateway"))
CLIENT_OBJ = f'<C Type="GatewayClient" V="174" U="{CL[:-1]}7" Title="Client" ProgType="1" GwAddr="192.168.9.10"/>'
PART_CL = document(live(CL, "Client", CLIENT_OBJ), prog(CL, "Client"))


def earlier(xml, key, check):
    """The command for ``key`` as an earlier release wrote it: digital, with the text ``check``."""
    import re
    pattern = rb'(<C Type="VirtualUdpInCmd"[^>]*?)Check="' + re.escape(key.encode()) + rb'=\\v"([^>]*?) Analog="true"'
    changed = re.sub(pattern, lambda m: m.group(1) + b'Check="' + check.encode() + b'"' + m.group(2), xml, count=1)
    assert changed != xml
    return changed


def analog(xml, check):
    return next(c.get("Analog") for c in managed(xml)[0].findall("C") if c.get("Check") == check)


def managed(xml):
    root = ET.fromstring(xml)
    inputs = [el for el in root.iter("C") if el.get("Type") == "VirtualUdpIn" and el.get("IName") == values.INAME]
    assert len(inputs) <= 1
    if not inputs:
        return None
    block = inputs[0]
    return block, [(c.get("IName"), c.get("U"), c.get("Check"), c.get("Title"), c.find("Display").get("Unit"))
                   for c in block.findall("C")]


def test_analog_values_carry_the_analog_flag_and_missing_flag_triggers_a_rebuild():
    patched, _ = values.patch_ha_values(SINGLE, ENTRIES)
    block = managed(patched)[0]
    flags = {c.get("Title"): c.get("Analog") for c in block.findall("C")}
    assert flags == {"Tor": "true", "Pool": "true"}  # on/off is analog too, so Loxone holds the state
    stripped = patched.replace(b' Analog="true"', b'')
    rebuilt, report = values.patch_ha_values(stripped, ENTRIES)
    assert report["ha_values_changed"] and b'Analog="true"' in rebuilt


def test_system_scheme_references_do_not_block_the_input():
    patched, report = values.patch_ha_values(with_scheme(SINGLE), ENTRIES)
    assert report["ha_values_changed"]
    assert [title for _, _, _, title, _ in managed(patched)[1]] == ["Tor", "Pool"]


def test_input_recreated_by_config_with_new_uuids_is_adopted_not_duplicated():
    patched, _ = values.patch_ha_values(SINGLE, ENTRIES)
    block = managed(patched)[0]
    # Config re-created the input and its commands with fresh UUIDs, kept our title and
    # short names, and the user renamed one command.
    foreign = patched
    for el in [block] + block.findall("C") + [co for c in block.findall("C") for co in c.findall("Co")]:
        foreign = foreign.replace(el.get("U").encode(), el.get("U")[:8].encode() + b"-dead-beef-" + el.get("U")[-16:].encode(), 1)
    foreign = foreign.replace(b'Title="Pool"', b'Title="Pooltemperatur"')
    assert managed(foreign)[0].get("U") != block.get("U")
    rebuilt, report = values.patch_ha_values(foreign, ENTRIES)
    assert report["ha_values_changed"]
    new_block, commands = managed(rebuilt)
    assert new_block.get("U") == block.get("U")  # the input is back on our deterministic identity
    # The commands keep the UUIDs Config gave them, so pages wired to them stay valid.
    assert [c[3] for c in commands] == ["Tor", "Pooltemperatur"] and rebuilt.count(b'IName="HAV1"') == 1
    assert all("-dead-beef-" in c[1] for c in commands)
    assert values.patch_ha_values(rebuilt, ENTRIES)[1]["ha_values_changed"] is False  # and it stays quiet


def test_user_changes_on_existing_commands_survive_a_rebuild():
    patched, _ = values.patch_ha_values(SINGLE, ENTRIES)
    # The user changed the scaling in Config.
    edited = patched.replace(b'Check="binary_sensor.tor=\\v" Signed="true" SourceValHigh="100"',
                             b'Check="binary_sensor.tor=\\v" Signed="true" SourceValHigh="10"')
    assert edited != patched
    rebuilt, report = values.patch_ha_values(edited, ENTRIES + [{"key": "sensor.neu", "title": "Neu", "digital": False}])
    assert report["ha_values_changed"]
    tor = next(c for c in managed(rebuilt)[0].findall("C") if c.get("Check") == "binary_sensor.tor=\\v")
    assert tor.get("Analog") == "true" and tor.get("SourceValHigh") == "10"


def test_input_and_commands_are_created_under_the_caption():
    patched, report = values.patch_ha_values(SINGLE, ENTRIES)
    assert report == {"ha_values": 2, "ha_values_changed": True}
    block, commands = managed(patched)
    assert block.get("Port") == "55556" and block.get("Title") == values.TITLE and block.get("V") == "178"
    parent = next(el for el in ET.fromstring(patched).iter("C") if el.get("Type") == "VirtualInCaption")
    assert block.get("U") in {el.get("U") for el in parent}
    assert [(c[0], c[2], c[3], c[4]) for c in commands] == [
        ("HAV1", "binary_sensor.tor=\\v", "Tor", "<v>"), ("HAV2", "sensor.pool=\\v", "Pool", "<v.2>")]
    doc = next(el for el in ET.fromstring(patched).iter("C") if el.get("Type") == "Document")
    assert doc.get("NumO") == str(len(list(ET.fromstring(patched).iter("C"))))
    # Deterministic identities: the same key yields the same UUIDs on every run.
    again, _ = values.patch_ha_values(SINGLE, list(reversed(ENTRIES)))
    assert managed(again)[1] == commands


def test_input_with_the_name_of_an_earlier_release_is_renamed_once():
    patched, _ = values.patch_ha_values(SINGLE, ENTRIES)
    block, commands = managed(patched)
    older = patched.replace(f'Title="{values.TITLE}"'.encode(), b'Title="HA Werte"')
    assert older != patched
    renamed, report = values.patch_ha_values(older, ENTRIES)
    assert report["ha_values_changed"]
    new_block, new_commands = managed(renamed)
    assert new_block.get("Title") == values.TITLE and new_block.get("U") == block.get("U")
    assert new_commands == commands  # same commands, same UUIDs: wiring in Config stays valid
    assert values.patch_ha_values(renamed, ENTRIES)[1]["ha_values_changed"] is False
    # A name the user chose in Config is not a reason to rebuild.
    own = patched.replace(f'Title="{values.TITLE}"'.encode(), b'Title="Werte aus HA"')
    assert values.patch_ha_values(own, ENTRIES)[0] == own


def test_unchanged_wish_list_leaves_program_untouched():
    patched, _ = values.patch_ha_values(SINGLE, ENTRIES)
    same, report = values.patch_ha_values(patched, ENTRIES)
    assert same == patched and report == {"ha_values": 2, "ha_values_changed": False}
    assert values.patch_ha_values(SINGLE, []) == (SINGLE, {"ha_values": 0, "ha_values_changed": False})


def test_changed_wish_list_rebuilds_but_keeps_user_titles():
    patched, _ = values.patch_ha_values(SINGLE, ENTRIES)
    renamed = patched.replace(b'Title="Pool"', b'Title="Pooltemperatur"')
    rebuilt, report = values.patch_ha_values(
        renamed, ENTRIES + [{"key": "climate.bad.temperature", "title": "Bad Soll", "digital": False}])
    assert report["ha_values_changed"] and report["ha_values"] == 3
    _, commands = managed(rebuilt)
    # Existing commands keep short name, UUID and the user's title; the new one gets the next number.
    assert [(c[0], c[3]) for c in commands] == [("HAV1", "Tor"), ("HAV3", "Bad Soll"), ("HAV2", "Pooltemperatur")]
    removed, _ = values.patch_ha_values(rebuilt, [])
    assert managed(removed) is None and b"Pooltemperatur" not in removed


def test_foreign_port_or_short_name_blocks_the_change():
    foreign = SINGLE.replace(CAPTION.encode(), CAPTION.encode()[:-2] + (
        b'><C Type="VirtualUdpIn" IName="VUI1" V="178" U="18f7cbc0-0000-0005-ffffa13734b4be2f" '
        b'Title="Fremd" Port="55556"/></C>'))
    with pytest.raises(ValueError) as caught:
        values.patch_ha_values(foreign, ENTRIES)
    assert caught.value.udp_code == "HA_VALUES_PORT_IN_USE"
    clash = SINGLE.replace(b'Title="Button &amp; contact"', b'Title="Button" IName="HAV7"')
    with pytest.raises(ValueError, match="short name"):
        values.patch_ha_values(clash, ENTRIES)
    with pytest.raises(ValueError, match="key"):
        values.patch_ha_values(SINGLE, [{"key": "sensor.a b", "title": "x", "digital": False}])


def test_gateway_project_and_partial_agree_and_client_is_untouched():
    full, _ = values.patch_ha_values(FULL, ENTRIES)
    part_gw, _ = values.patch_ha_values(PART_GW, ENTRIES)
    assert managed(full)[1] == managed(part_gw)[1]
    captions = {el.get("U"): [c.get("Type") for c in el]
                for el in ET.fromstring(full).iter("C") if el.get("Type") == "VirtualInCaption"}
    assert captions == {GW[:-1] + "4": ["VirtualUdpIn"], CL[:-1] + "4": []}
    assert values.patch_ha_values(PART_CL, ENTRIES) == (PART_CL, {"ha_values": 0, "ha_values_changed": False})


def test_prepare_places_the_input_in_project_and_gateway_partial_only():
    from test_gateway_udp import archive
    from test_udp_install import TARGET, program
    raw = archive(full=FULL, parts=(PART_GW, PART_CL))
    result, report = program.prepare(raw, TARGET, set(), gateway=True, ha_values=ENTRIES)
    assert report["ha_values"] == 2 and report["ha_values_changed"]
    members = program.program_members(result)
    project = program.unpack(result, gateway=True)[1]
    assert managed(project)[1] == managed(members["sps0.LoxCC"])[1]
    assert managed(members["sps1.LoxCC"]) is None
    unchanged, again = program.prepare(result, TARGET, set(), gateway=True, ha_values=ENTRIES)
    assert unchanged == result and again["ha_values_changed"] is False
    without, _ = program.prepare(raw, TARGET, set(), gateway=True)  # None: Weg 3 untouched
    assert managed(program.unpack(without, gateway=True)[1]) is None


def test_digital_and_number_values_both_get_the_value_placeholder():
    patched, _ = values.patch_ha_values(SINGLE, ENTRIES)
    checks = {c[3]: c[2] for c in managed(patched)[1]}
    # Measured on a real Miniserver: a digital command never fires on "=\\v" and only pulses on "=1".
    assert checks == {"Tor": "binary_sensor.tor=\\v", "Pool": "sensor.pool=\\v"}


@pytest.mark.parametrize("check", ["binary_sensor.tor=1", "binary_sensor.tor=\\v"])  # 1.8.1 to 1.8.4, 1.8.0
def test_digital_command_of_an_earlier_release_turns_analog_and_keeps_identity(check):
    patched, _ = values.patch_ha_values(SINGLE, ENTRIES)
    old = earlier(patched, "binary_sensor.tor", check)
    rebuilt, report = values.patch_ha_values(old, ENTRIES)
    assert report["ha_values_changed"]
    before = {c[0]: c[1] for c in managed(old)[1]}
    after = {c[0]: (c[1], c[2], c[3]) for c in managed(rebuilt)[1]}
    assert after["HAV1"] == (before["HAV1"], "binary_sensor.tor=\\v", "Tor")  # same UUID, short name and title
    assert analog(rebuilt, "binary_sensor.tor=\\v") == "true"
    assert values.patch_ha_values(rebuilt, ENTRIES)[1]["ha_values_changed"] is False


def test_user_edited_recognition_text_is_kept_and_stays_quiet():
    patched, _ = values.patch_ha_values(SINGLE, ENTRIES)
    edited = earlier(patched, "binary_sensor.tor", "binary_sensor.tor=ein")  # the user's own digital text
    same, report = values.patch_ha_values(edited, ENTRIES)
    assert same == edited and report["ha_values_changed"] is False
    rebuilt, _ = values.patch_ha_values(edited, ENTRIES + [{"key": "sensor.neu", "title": "Neu", "digital": False}])
    assert "binary_sensor.tor=ein" in [c[2] for c in managed(rebuilt)[1]]


def test_default_attributes_config_strips_on_save_do_not_cause_a_rebuild():
    patched, _ = values.patch_ha_values(SINGLE, ENTRIES)
    # Loxone Config drops attributes that hold their default when it saves the project.
    saved = patched.replace(b' MinChange="0"', b'').replace(b' MinTime="0"', b'')
    assert saved != patched
    assert values.patch_ha_values(saved, ENTRIES) == (saved, {"ha_values": 2, "ha_values_changed": False})


def with_command(xml, check, title, iname, u, first=True):
    """Insert a command the user created in Config into the managed input."""
    import re
    tag = re.search(rb'<C Type="VirtualUdpIn" IName="HAV"[^>]*>', xml).group(0)
    cmd = (f'<C Type="VirtualUdpInCmd" IName="{iname}" V="178" U="{u}" Title="{title}" Cl="238,238,238" Nio="2" '
           f'WF="16400" Check="{check}" Signed="true" SourceValHigh="100" DestValHigh="100" '
           f'MinVal="-1000000000" MaxVal="1000000000"><Co K="AQ" U="{u[:-2]}aa"/><Co K="Q" U="{u[:-2]}bb"/>'
           f'<Display Type="1" Unit="&lt;v&gt;" StateOnly="true"/></C>').encode()
    return xml.replace(tag, tag + cmd, 1) if first else xml.replace(b"</C></C><C Type=\"LoggerOutCaption\"", cmd + b"</C></C><C Type=\"LoggerOutCaption\"", 1)


MORE = ENTRIES + [{"key": "sensor.neu", "title": "Neu", "digital": False}]
TWIN_U = "aaaaaaaa-0000-0000-ffffa13734b4be2f"


def test_extra_command_for_the_same_key_survives_a_rebuild():
    # Nothing documents a command for the state 0, so a user adds "tor=0" next to ours.
    patched, _ = values.patch_ha_values(SINGLE, ENTRIES)
    twin = with_command(patched, "binary_sensor.tor=0", "Tor aus", "VUIC9", TWIN_U)
    rebuilt, report = values.patch_ha_values(twin, MORE)
    assert report["ha_values_changed"]
    commands = managed(rebuilt)[1]
    assert (TWIN_U, "binary_sensor.tor=0") in [(c[1], c[2]) for c in commands]
    assert analog(rebuilt, "binary_sensor.tor=0") is None  # the user's digital command stays digital
    assert sum(1 for c in commands if c[2] == "binary_sensor.tor=\\v") == 1  # ours is still there with its UUID


def test_pulse_command_is_migrated_even_when_a_twin_comes_first():
    patched, _ = values.patch_ha_values(SINGLE, ENTRIES)
    old = earlier(patched, "binary_sensor.tor", "binary_sensor.tor=1")
    twin = with_command(old, "binary_sensor.tor=0", "Tor aus", "VUIC9", TWIN_U)
    rebuilt, report = values.patch_ha_values(twin, ENTRIES)
    assert report["ha_values_changed"]
    checks = [c[2] for c in managed(rebuilt)[1]]
    assert "binary_sensor.tor=\\v" in checks and "binary_sensor.tor=0" in checks
    assert "binary_sensor.tor=1" not in checks
    assert analog(rebuilt, "binary_sensor.tor=\\v") == "true" and analog(rebuilt, "binary_sensor.tor=0") is None


def test_command_without_a_recognisable_key_is_kept():
    patched, _ = values.patch_ha_values(SINGLE, ENTRIES)
    foreign = with_command(patched, "Tor ein", "Mein Befehl", "VUIC8", TWIN_U)
    quiet = values.patch_ha_values(foreign, ENTRIES)
    assert quiet == (foreign, {"ha_values": 2, "ha_values_changed": False})
    rebuilt, _ = values.patch_ha_values(foreign, MORE)
    assert (TWIN_U, "Tor ein", "Mein Befehl") in [(c[1], c[2], c[3]) for c in managed(rebuilt)[1]]


def test_command_switched_to_analog_gets_the_value_placeholder_too():
    # An entity that turned from digital to numeric: the exact text "...=1" would never carry a value.
    number = [{"key": "sensor.pool", "title": "Pool", "digital": False}]
    patched, _ = values.patch_ha_values(SINGLE, number)
    old = earlier(patched, "sensor.pool", "sensor.pool=1")
    rebuilt, report = values.patch_ha_values(old, number)
    assert report["ha_values_changed"]
    block, commands = managed(rebuilt)
    assert commands[0][2] == "sensor.pool=\\v" and block.find("C").get("Analog") == "true"
    assert values.patch_ha_values(rebuilt, [{"key": "sensor.pool", "title": "Pool", "digital": False}])[1]["ha_values_changed"] is False


def test_config_save_of_an_older_project_waits_for_a_deliberate_check(tmp_path):
    """Reported case: 1.8.5b1 made a command analog, Config saved the older digital one again."""
    import io
    import threading
    import zipfile
    from test_gateway_udp import archive
    from test_udp_install import TARGET, FakeClient, installer, program
    entries = [{"key": "light.whirlpool", "title": "Whirlpool", "digital": True}]
    select = lambda raw, xml: set()
    current = program.prepare(archive(FULL, (PART_GW, PART_CL)), TARGET, set(), gateway=True, ha_values=entries)[0]
    assert program.prepare(current, TARGET, set(), gateway=True, ha_values=entries)[0] == current

    def older(xml):
        return xml.replace(b' Analog="true"', b"").replace(b"light.whirlpool=\v", b"light.whirlpool=1")
    output = io.BytesIO()
    with zipfile.ZipFile(io.BytesIO(current)) as source, zipfile.ZipFile(output, "w", zipfile.ZIP_DEFLATED) as target:
        for name in source.namelist():
            content = source.read(name)
            if name == "sps.Loxone":
                content = older(content)
            elif name.startswith("sps") and name.endswith(".LoxCC"):
                content = program.encode(older(program.decode(content)))
            target.writestr(name, content)
    client = FakeClient(tmp_path)
    client.raw = output.getvalue()
    deferred = installer.install(client, str(tmp_path), 55555, select, threading.Event(), gateway=True,
                                 ha_values=entries, allow_upload=False)
    assert deferred["state"] == "upload_deferred" and client.events == []
    deliberate = installer.install(client, str(tmp_path), 55555, select, threading.Event(), gateway=True,
                                   ha_values=entries)
    assert deliberate["state"] == "restarting" and client.events == ["ftp", "upload", "activate", "restart"]


NUMBER = [{"key": "input_select.mode", "title": "Modus", "digital": False}]


def command_xml(xml, u):
    return next(ET.tostring(c) for c in managed(xml)[0].findall("C") if c.get("U") == u)


@pytest.mark.parametrize("entries,check", [
    (ENTRIES, "binary_sensor.tor=1"), (ENTRIES, "binary_sensor.tor=\\v"), (ENTRIES, "sensor.pool=1"),
    (NUMBER, "input_select.mode=2"), (NUMBER, "input_select.mode=1"), (NUMBER, "input_select.mode=\\v"),
])
@pytest.mark.parametrize("first", [True, False])
def test_digital_command_of_the_user_next_to_ours_is_never_changed(entries, check, first):
    patched, _ = values.patch_ha_values(SINGLE, entries)
    own = with_command(patched, check, "Mein Impuls", "VUIC9", TWIN_U)
    if not first:
        block = managed(patched)[0]
        root = ET.fromstring(own)
        parent = next(el for el in root.iter("C") if el.get("U") == block.get("U"))
        twin = next(c for c in parent if c.get("U") == TWIN_U)
        parent.remove(twin)
        parent.append(twin)
        own = ET.tostring(root)
    assert values.patch_ha_values(own, entries) == (own, {"ha_values": len(entries), "ha_values_changed": False})
    # A rebuild for another reason keeps it as well.
    more = entries + [{"key": "sensor.neu", "title": "Neu", "digital": False}]
    rebuilt, report = values.patch_ha_values(own, more)
    assert report["ha_values_changed"] and command_xml(rebuilt, TWIN_U).strip() == command_xml(own, TWIN_U).strip()
    assert values.patch_ha_values(rebuilt, more)[0] == rebuilt


def test_only_our_command_is_migrated_when_the_user_wrote_the_same_text():
    patched, _ = values.patch_ha_values(SINGLE, ENTRIES)
    old = earlier(patched, "binary_sensor.tor", "binary_sensor.tor=1")
    twin = with_command(old, "binary_sensor.tor=1", "Mein Impuls", "VUIC9", TWIN_U)
    rebuilt, report = values.patch_ha_values(twin, ENTRIES)
    assert report["ha_values_changed"]
    assert command_xml(rebuilt, TWIN_U) == command_xml(twin, TWIN_U)
    assert analog(rebuilt, "binary_sensor.tor=\\v") == "true"
    assert values.patch_ha_values(rebuilt, ENTRIES)[0] == rebuilt


@pytest.mark.parametrize("key,check", [
    ("binary_sensor.tor", "binary_sensor.tor=1"), ("binary_sensor.tor", "binary_sensor.tor=\\v"),
    ("sensor.pool", "sensor.pool=1"), ("sensor.pool", "sensor.pool=\\v")])
def test_earlier_command_recreated_by_config_is_still_migrated(key, check):
    patched, _ = values.patch_ha_values(SINGLE, ENTRIES)
    old = earlier(patched, key, check)
    command = next(c for c in managed(old)[0].findall("C") if c.get("Check") == check)
    for el in [command] + command.findall("Co"):
        old = old.replace(el.get("U").encode(), el.get("U")[:8].encode() + b"-dead-beef-" + el.get("U")[-16:].encode())
    rebuilt, report = values.patch_ha_values(old, ENTRIES)
    assert report["ha_values_changed"] and len(managed(rebuilt)[1]) == 2
    migrated = next(c for c in managed(rebuilt)[0].findall("C") if c.get("Check") == key + "=\\v")
    assert "-dead-beef-" in migrated.get("U") and migrated.get("Analog") == "true"
    assert values.patch_ha_values(rebuilt, ENTRIES)[0] == rebuilt


@pytest.mark.parametrize("check", ["input_select.mode=2", "input_select.mode=1", "input_select.mode=\\v"])
@pytest.mark.parametrize("digital", [False, True])
@pytest.mark.parametrize("remove", [False, True])
def test_key_with_only_a_command_of_the_user_gets_ours_added_once(check, digital, remove):
    # The user made a pulse in Loxone Config before labelling the entity in HA.
    patched, _ = values.patch_ha_values(SINGLE, ENTRIES)
    own = with_command(patched, check, "Mein Impuls", "VUIC9", TWIN_U)
    wish = ENTRIES + [{**NUMBER[0], "digital": digital}]
    rebuilt, report = values.patch_ha_values(own, wish, remove=remove)
    assert report["ha_values_changed"]
    assert command_xml(rebuilt, TWIN_U) == command_xml(own, TWIN_U)
    added = [c for c in managed(rebuilt)[0].findall("C") if c.get("Check") == "input_select.mode=\\v" and c.get("U") != TWIN_U]
    assert [c.get("Analog") for c in added] == ["true"]
    assert values.patch_ha_values(rebuilt, wish, remove=remove)[0] == rebuilt


def test_pulse_keys_names_the_commands_earlier_releases_wrote():
    assert values.pulse_keys(SINGLE) == set()
    patched, _ = values.patch_ha_values(SINGLE, ENTRIES)
    assert values.pulse_keys(patched) == set()
    old = earlier(earlier(patched, "binary_sensor.tor", "binary_sensor.tor=1"), "sensor.pool", "sensor.pool=\\v")
    assert values.pulse_keys(old) == {"binary_sensor.tor", "sensor.pool"}
    # Pulses of the user are not ours, neither next to our command nor alone.
    own = with_command(patched, "binary_sensor.tor=1", "Mein Impuls", "VUIC9", TWIN_U)
    own = with_command(own, "light.flur=1", "Flur", "VUIC8", TWIN_U.replace("aaaaaaaa", "bbbbbbbb"))
    assert values.pulse_keys(own) == set()
    # The input is found by its title or short name too, once Config gave everything new UUIDs.
    block = managed(old)[0]
    recreated = old
    for el in block.iter():
        if el.get("U"):
            recreated = recreated.replace(el.get("U").encode(), el.get("U")[:8].encode() + b"-dead-beef-" + el.get("U")[-16:].encode())
    for renamed in (recreated, recreated.replace(values.TITLE.encode(), b"Werte aus HA"),
                    recreated.replace(values.TITLE.encode(), b"HA Werte").replace(b'IName="HAV"', b'IName="VUI3"')):
        assert values.pulse_keys(renamed) == {"binary_sensor.tor", "sensor.pool"}
    # An input without commands is still ours.
    assert values.pulse_keys(b'<C Type="Document" U="18f7cbc0-0000-0000-ffffa13734b4be2f">'
                             b'<C Type="VirtualUdpIn" IName="HAV"/></C>') == set()
    assert values.pulse_keys(PART_CL) == set()


@pytest.mark.parametrize("check", ["Tor ein", "binary_sensor.anderes=\\v"])
def test_our_command_with_a_new_recognition_of_the_user_is_not_added_twice(check):
    patched, _ = values.patch_ha_values(SINGLE, ENTRIES)
    edited = patched.replace(b'Check="binary_sensor.tor=\\v"', f'Check="{check}"'.encode())
    assert edited != patched
    assert values.patch_ha_values(edited, ENTRIES, remove=False)[0] == edited


def test_without_removal_unlisted_commands_stay():
    patched, _ = values.patch_ha_values(SINGLE, ENTRIES)
    for fewer in (ENTRIES[:1], []):
        same, report = values.patch_ha_values(patched, fewer, remove=False)
        assert same == patched and report["ha_values_changed"] is False
    # Another value is added: the unlisted ones are still there with name and UUID.
    rebuilt, report = values.patch_ha_values(patched, MORE[2:], remove=False)
    assert report["ha_values_changed"]
    commands = managed(rebuilt)[1]
    assert set(managed(patched)[1]) < set(commands) and len(commands) == 3
    assert values.patch_ha_values(rebuilt, MORE[2:], remove=False)[0] == rebuilt
    # The input of an earlier release is renamed without losing anything, also with an empty list.
    older = patched.replace(f'Title="{values.TITLE}"'.encode(), b'Title="HA Werte"')
    renamed, _ = values.patch_ha_values(older, [], remove=False)
    assert managed(renamed)[0].get("Title") == values.TITLE and managed(renamed)[1] == managed(patched)[1]
    removed, report = values.patch_ha_values(rebuilt, MORE[2:])
    assert report["ha_values_changed"] and [c[2] for c in managed(removed)[1]] == ["sensor.neu=\\v"]


@pytest.mark.parametrize("gateway", [False, True])
def test_prepare_without_removal_returns_the_same_archive(gateway):
    import test_gateway_udp
    import test_udp_install
    from test_udp_install import TARGET, program
    raw = test_gateway_udp.archive(FULL, (PART_GW, PART_CL)) if gateway else test_udp_install.archive(SINGLE)
    full, _ = program.prepare(raw, TARGET, set(), gateway=gateway, ha_values=MORE)
    assert program.prepare(full, TARGET, set(), gateway=gateway, ha_values=ENTRIES, ha_values_remove=False)[0] == full
    fewer, report = program.prepare(full, TARGET, set(), gateway=gateway, ha_values=ENTRIES)
    assert report["ha_values_changed"] and len(managed(program.unpack(fewer, gateway)[1])[1]) == 2
    assert program.prepare(fewer, TARGET, set(), gateway=gateway, ha_values=ENTRIES)[0] == fewer
