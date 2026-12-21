"""Weg 3 on block parameters: value and trigger command, remanent memory, wiring and unwiring."""
from types import SimpleNamespace as NS
import xml.etree.ElementTree as ET

from test_udp_install import XML, module, with_scheme
from test_ha_values_program import CAPTION, FULL

values_program = module("ha_values_program")
wiring = module("param_wiring")
params = module("block_parameters")
values = module("ha_values")

BLOCK = "18f7cbc0-0000-0010-ffffa13734b4be2f"
TIME_END = "18f7cbc0-0000-0011-00ffa13734b4be2f"
USER_WIRED = "18f7cbc0-0000-0012-01ffa13734b4be2f"
PAGE_BLOCK = (f'<C Type="Page" V="178" U="18f7cbc0-0000-0003-ffffa13734b4be2f" Title="Customer logic">'
              f'<C Type="AutoJalousie" V="178" U="{BLOCK}" Title="Beschattung" Px="5952" Py="576" Px2="8640" Py2="2040">'
              f'<Co K="TimeEnd" Def="75" U="{TIME_END}" />'
              f'<Co K="TimeEndDown" Def="70" Nc="1" U="{USER_WIRED}"><In Input="18f7cbc0-0000-0013-00ffa13734b4be2f" /></Co>'
              f'<IoData Visu="true" /></C></C>')
SINGLE = (XML.replace(b'  <C Type="LoggerOutCaption"', CAPTION.encode() + b'\n  <C Type="LoggerOutCaption"')
          .replace(b'<C Type="Page" V="178" U="18f7cbc0-0000-0003-ffffa13734b4be2f" Title="Customer logic"/>',
                   PAGE_BLOCK.encode()))
KEY = "number.beschattung_opening_duration"
ENTRY = {"key": KEY, "entity_id": KEY, "attribute": None, "title": "Opening duration", "digital": False,
         "target": TIME_END}


def patch(xml, entries):
    program_entries = values.program_entries(entries)
    xml, _ = values_program.patch_ha_values(xml, program_entries)
    return wiring.patch_parameter_wiring(xml, program_entries)


def connector(xml, uid):
    return next(co for co in ET.fromstring(xml).iter("Co") if co.get("U") == uid)


def test_program_gets_value_and_trigger_commands():
    entries = values.program_entries([ENTRY])
    assert [e["key"] for e in entries] == [KEY, KEY + ".set"]
    assert entries[0]["target"] == TIME_END and "target" not in entries[1]


def test_parameter_is_fed_by_a_remanent_memory_on_its_page():
    xml, report = patch(SINGLE, [ENTRY])
    assert report["param_wired"] == 1 and report["param_skipped"] == []
    root = ET.fromstring(xml)
    i = params.ids("18f7cbc0-0000-0000-ffffa13734b4be2f", TIME_END)
    page = next(el for el in root.iter("C") if el.get("Type") == "Page")
    added = {el.get("U"): el for el in page.findall("C")}
    memory = added[i["memory"]]
    assert memory.find("Co[@K='Remanence']").get("Inv") == "true"
    commands = {c.get("Check"): c for c in root.iter("C") if c.get("Type") == "VirtualUdpInCmd"}
    value_cmd, set_cmd = commands[KEY + "=\\v"], commands[KEY + ".set=\\v"]
    assert value_cmd.get("Analog") == set_cmd.get("Analog") == "true"
    assert added[i["value_ref"]].get("Ref") == value_cmd.get("U")
    assert added[i["set_ref"]].get("Ref") == set_cmd.get("U")
    assert memory.find("Co[@K='Input']/In").get("Input") == i["value_ref_AQ"]
    assert memory.find("Co[@K='Trigger']/In").get("Input") == i["set_ref_Q"]
    feed = connector(xml, TIME_END)
    assert feed.get("Def") == "75" and feed.find("In").get("Input") == i["memory_AQ"]
    # The parameter now counts as held by HA, the user's wiring stays untouched.
    found = {p["unique_id"]: p for p in params.enumerate_parameters(xml)}
    assert found[TIME_END]["ha_wired"] is True
    assert TIME_END not in params.parameter_values(xml)
    assert connector(xml, USER_WIRED).find("In").get("Input") == "18f7cbc0-0000-0013-00ffa13734b4be2f"


def test_second_run_changes_nothing_and_unwiring_restores_the_original():
    once, _ = patch(SINGLE, [ENTRY])
    twice, report = patch(once, [ENTRY])
    assert twice == once and report["param_wired"] == 1
    removed, _ = patch(once, [])
    root = ET.fromstring(removed)
    assert not [el for el in root.iter("C") if el.get("Type") in {"AMemory", "InputRef"}]
    restored = connector(removed, TIME_END)
    assert restored.find("In") is None and restored.get("Nc") is None and restored.get("Def") == "75"


def assert_wired_to(xml, key):
    """Our three objects exist once and every link resolves to the commands of ``key``."""
    root = ET.fromstring(xml)
    i = params.ids("18f7cbc0-0000-0000-ffffa13734b4be2f", TIME_END)
    uids = [el.get("U") for el in root.iter("C")]
    assert [uids.count(i[name]) for name in ("memory", "value_ref", "set_ref")] == [1, 1, 1]
    found = {el.get("U"): el for el in root.iter("C")}
    commands = {c.get("Check"): c for c in root.iter("C") if c.get("Type") == "VirtualUdpInCmd"}
    for ref, check in (("value_ref", key + "=\\v"), ("set_ref", key + ".set=\\v")):
        command = commands[check]
        outputs = {co.get("K"): co.get("U") for co in command.findall("Co")}
        assert found[i[ref]].get("Ref") == command.get("U")
        assert [In.get("Input") for In in found[i[ref]].iter("In")] == [outputs["AQ"], outputs["Q"]]
    memory = found[i["memory"]]
    assert memory.find("Co[@K='Input']/In").get("Input") == i["value_ref_AQ"]
    assert memory.find("Co[@K='Trigger']/In").get("Input") == i["set_ref_Q"]
    assert connector(xml, TIME_END).find("In").get("Input") == i["memory_AQ"]


def without(xml, *types):
    """What Config leaves after the user deleted our objects of ``types``: no links to them."""
    root = ET.fromstring(xml)
    gone = set()
    for page in root.iter("C"):
        for el in page.findall("C"):
            if el.get("Type") in types:
                page.remove(el)
                gone |= {co.get("U") for co in el.iter("Co")}
    for co in root.iter("Co"):
        for link in co.findall("In"):
            if link.get("Input") in gone:
                co.remove(link)
    return ET.tostring(root, encoding="utf-8")


def test_renamed_entity_is_rewired_to_its_new_commands():
    once, _ = patch(SINGLE, [ENTRY])
    renamed = "number.beschattung_oeffnungsdauer"
    xml, report = patch(once, [{**ENTRY, "key": renamed, "entity_id": renamed}])
    assert report["param_wired"] == 1
    assert_wired_to(xml, renamed)


def test_deleted_memory_is_rebuilt_without_duplicate_ids():
    once, _ = patch(SINGLE, [ENTRY])
    xml, report = patch(without(once, "AMemory"), [ENTRY])
    assert report["param_wired"] == 1
    assert_wired_to(xml, KEY)


def test_deleted_input_refs_are_rebuilt():
    once, _ = patch(SINGLE, [ENTRY])
    xml, report = patch(without(once, "InputRef"), [ENTRY])
    assert report["param_wired"] == 1
    assert_wired_to(xml, KEY)


def test_leftovers_of_an_unwanted_parameter_are_removed():
    once, _ = patch(SINGLE, [ENTRY])
    xml, _ = patch(without(once, "AMemory"), [])
    i = params.ids("18f7cbc0-0000-0000-ffffa13734b4be2f", TIME_END)

    def dangling(xml):
        root = ET.fromstring(xml)
        uids = {el.get("U") for el in root.iter() if el.get("U")}
        assert not uids & {i["memory"], i["value_ref"], i["set_ref"]}
        links = {el.get("Ref") for el in root.iter("C") if el.get("Ref")} | {el.get("Input") for el in root.iter("In")}
        return links - uids
    assert dangling(xml) == dangling(SINGLE)


def test_user_wired_parameter_is_never_rewired():
    xml, report = patch(SINGLE, [{**ENTRY, "target": USER_WIRED}])
    assert report["param_wired"] == 0 and report["param_skipped"] == [USER_WIRED.lower()]
    assert not [el for el in ET.fromstring(xml).iter("C") if el.get("Type") == "AMemory"]


def test_system_scheme_references_do_not_block_the_wiring():
    entries = values.program_entries([ENTRY])
    xml, _ = values_program.patch_ha_values(SINGLE, entries)
    wired, report = wiring.patch_parameter_wiring(with_scheme(xml), entries)
    assert report["param_wired"] == 1 and wired != with_scheme(xml)


def test_gateway_projects_are_not_wired():
    _, report = wiring.patch_parameter_wiring(FULL, values.program_entries([ENTRY]))
    assert report["param_wired"] == 0 and report["param_skipped"] == [TIME_END.lower()]


class Socket:
    def __init__(self):
        self.sent = []

    def sendto(self, data, address):
        self.sent.append(data.decode())


def test_value_goes_out_before_the_trigger_edge():
    later = []
    hass = NS(states=NS(get={KEY: NS(state="90", attributes={})}.get),
              loop=NS(call_later=lambda delay, func, *args: later.append((delay, func, args))))
    sender = values.HaValuesSender(hass, [ENTRY], "ms.invalid", 55556)
    sender.socket = Socket()
    sender.address = ("192.0.2.1", 55556)  # resolved at start
    sender.send_all()
    for _, func, args in sorted(later, key=lambda item: item[0]):
        func(*args)
    assert sender.socket.sent == [f"{KEY}=90", f"{KEY}.set=1", f"{KEY}.set=0"]


def our_objects(xml):
    return [el for el in ET.fromstring(xml).iter("C") if el.get("Type") in {"AMemory", "InputRef"}]


def test_without_removal_unwanted_wiring_stays():
    once, _ = patch(SINGLE, [ENTRY])
    same, report = wiring.patch_parameter_wiring(once, [], remove=False)
    assert same == once and report["param_wired"] == 0
    # Wanted wiring is still completed.
    damaged = without(once, "AMemory")
    xml, report = wiring.patch_parameter_wiring(damaged, values.program_entries([ENTRY]), remove=False)
    assert report["param_wired"] == 1
    assert_wired_to(xml, KEY)


def test_prepare_without_removal_keeps_a_wired_parameter():
    from test_udp_install import TARGET, archive, program
    wired, _ = program.prepare(archive(SINGLE), TARGET, set(), ha_values=values.program_entries([ENTRY]))
    assert program.prepare(wired, TARGET, set(), ha_values=[], ha_values_remove=False)[0] == wired
    removed, _ = program.prepare(wired, TARGET, set(), ha_values=[])
    assert not our_objects(program.unpack(removed)[1])
    assert program.prepare(removed, TARGET, set(), ha_values=[])[0] == removed


def without_block(xml):
    """What Config leaves after the user deleted only the block: memory and references stay."""
    root = ET.fromstring(xml)
    page = next(el for el in root.iter("C") if el.get("Type") == "Page")
    page.remove(next(el for el in page if el.get("U") == BLOCK))
    return ET.tostring(root, encoding="utf-8")


def test_deleted_block_leaves_no_orphans():
    once, _ = patch(SINGLE, [ENTRY])
    deleted = without_block(once)
    assert len(our_objects(deleted)) == 3
    cleaned, _ = patch(deleted, [])
    assert not our_objects(cleaned) and b"VirtualUdpIn" not in cleaned
    assert patch(cleaned, [])[0] == cleaned
    # Without the memory nothing proves that the references are ours: they stay.
    alone = without(deleted, "AMemory")
    assert len(our_objects(alone)) == 2 and wiring.patch_parameter_wiring(alone, [])[0] == alone
    # A check that may not remove, or one whose list still holds the parameter, leaves them.
    assert wiring.patch_parameter_wiring(deleted, [], remove=False)[0] == deleted
    assert patch(deleted, [ENTRY])[0] == deleted


def test_deleted_block_cleanup_leaves_the_wiring_of_other_parameters():
    other = "18f7cbc0-0000-0021-00ffa13734b4be2f"
    second = (f'<C Type="AutoJalousie" V="178" U="18f7cbc0-0000-0020-ffffa13734b4be2f" Title="Zweite" Px="5952" '
              f'Py="4000"><Co K="TimeEnd" Def="60" U="{other}" /></C>').encode()
    both = SINGLE.replace(b"</C></C>", b"</C>" + second + b"</C>", 1)
    entries = [ENTRY, {**ENTRY, "key": "number.zweite", "entity_id": "number.zweite", "target": other}]
    deleted = without_block(patch(both, entries)[0])
    assert len(our_objects(deleted)) == 6
    cleaned, report = patch(deleted, entries[1:])
    i = params.ids("18f7cbc0-0000-0000-ffffa13734b4be2f", other)
    assert report["param_wired"] == 1
    assert {el.get("U") for el in our_objects(cleaned)} == {i["memory"], i["value_ref"], i["set_ref"]}


def test_deleted_block_cleanup_touches_only_unused_objects_of_ours():
    once, _ = patch(SINGLE, [ENTRY])
    deleted = without_block(once)
    # The user feeds another block from our memory: it is in use.
    memory = params.ids("18f7cbc0-0000-0000-ffffa13734b4be2f", TIME_END)["memory_AQ"]
    used = deleted.replace(
        b'Title="Customer logic">', b'Title="Customer logic"><C Type="Monoflop" V="178" '
        b'U="18f7cbc0-0000-0030-ffffa13734b4be2f"><Co K="I" U="18f7cbc0-0000-0031-00ffa13734b4be2f"><In Input="'
        + memory.encode() + b'"/></Co></C>', 1)
    assert used != deleted
    assert wiring.patch_parameter_wiring(used, [])[0] == used
    # A memory Config numbered itself is the user's, even with our title, e.g. a copy of ours.
    copy = (f'<C Type="AMemory" V="178" U="18f7cbc0-0000-5040-ffffa13734b4be2f" Title="{wiring.TITLE}">'
            '<Co K="Input" U="18f7cbc0-0000-5041-00ffa13734b4be2f"/>'
            '<Co K="AQ" U="18f7cbc0-0000-5042-04ffa13734b4be2f"/></C>').encode()
    copied = SINGLE.replace(b'Title="Customer logic">', b'Title="Customer logic">' + copy, 1)
    assert copied != SINGLE and wiring.patch_parameter_wiring(copied, [])[0] == copied


def test_unwired_references_config_numbered_itself_are_never_removed():
    # Config gives a reference connector UUIDs with a tail of its own, and by chance the
    # third group starts with a 5 like in our uuid5 values.
    def ref(n, tail):
        connectors = "".join(f'<Co K="{k}" U="18f7cbc0-0{n}0{i}-5a7c-{i:02d}ff{tail}"/>' for i, k in enumerate(("AI", "I", "AQ", "Q")))
        return (f'<C Type="InputRef" V="178" U="18f7cbc0-0{n}09-5a7c-ffffa13734b4be2f" Title="Fenster" '
                f'Ref="{BLOCK}" Analog="true">{connectors}</C>')

    def on_page(content):
        changed = SINGLE.replace(b'Title="Customer logic">', b'Title="Customer logic">' + content.encode(), 1)
        assert changed != SINGLE
        return changed
    unwired = on_page(ref(1, "9d3f61c02b7e") + ref(2, "4b18ee7052aa"))
    assert wiring.patch_parameter_wiring(unwired, [])[0] == unwired
    # Not even next to a memory with our title that something else feeds.
    memory = (f'<C Type="AMemory" V="178" U="18f7cbc0-0309-5a7c-ffffa13734b4be2f" Title="{wiring.TITLE}">'
              f'<Co K="Input" U="18f7cbc0-0300-5a7c-00ff9d3f61c02b7e"><In Input="{TIME_END}"/></Co>'
              '<Co K="Trigger" U="18f7cbc0-0301-5a7c-01ff9d3f61c02b7e"/>'
              '<Co K="AQ" U="18f7cbc0-0304-5a7c-04ff9d3f61c02b7e"/></C>')
    fed_elsewhere = on_page(ref(1, "9d3f61c02b7e") + memory)
    assert wiring.patch_parameter_wiring(fed_elsewhere, [])[0] == fed_elsewhere


def test_digital_twin_of_the_user_does_not_take_over_the_wiring():
    once, _ = patch(SINGLE, [ENTRY])
    root = ET.fromstring(once)
    block = next(el for el in root.iter("C") if el.get("Type") == "VirtualUdpIn")
    own = ET.SubElement(block, "C", Type="VirtualUdpInCmd", IName="VUIC9", V="178", Check=KEY + "=\\v",
                        U="aaaaaaaa-0000-0000-ffffa13734b4be2f", Title="Eigener")
    ET.SubElement(own, "Co", K="AQ", U="aaaaaaaa-0000-0001-00ffa13734b4be2f")
    ET.SubElement(own, "Co", K="Q", U="aaaaaaaa-0000-0001-01ffa13734b4be2f")
    twin = ET.tostring(root)
    assert patch(twin, [ENTRY])[0] == twin
