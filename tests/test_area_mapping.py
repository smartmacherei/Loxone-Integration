"""Room UUID mappings must not take ownership of manual HA assignments."""
import importlib.util
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1] / "custom_components/loxone"


def mapping_module():
    spec = importlib.util.spec_from_file_location("area_mapping", ROOT / "area_mapping.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def entity(entity_id="light.demo", room="r1", **kwargs):
    return dict(entity_id=entity_id, config_entry_id="entry", platform="loxone",
                unique_id=room, device_id="device", area_id=None, **kwargs)


def plan(entities=None, device_area=None, mapping=None, owned=None, new=True):
    return mapping_module().plan_mapping(
        "entry", entities or [entity()],
        [{"id": "device", "area_id": device_area, "config_entries": ["entry"]}],
        {"r1": "r1", "r2": "r2"}, mapping or {"r1": "office"},
        {"office", "kitchen"}, owned or {}, {"device"} if new else set(),
    )


def test_new_device_uses_selected_existing_area():
    devices, entities, owned = plan()
    assert devices == {"device": "office"}
    assert entities == {}
    assert owned["devices"] == {"device": "office"}


def test_preexisting_manual_device_area_is_not_overwritten():
    devices, entities, owned = plan(device_area="kitchen", new=False)
    assert devices == entities == {}
    assert owned["devices"] == {}


def test_owned_mapping_can_change_without_touching_manual_entity_area():
    devices, entities, owned = plan(
        [dict(entity(), area_id="personal")], device_area="office",
        mapping={"r1": "kitchen"}, owned={"devices": {"device": "office"}}, new=False,
    )
    assert devices == {"device": "kitchen"}
    assert entities == {}


def test_multiroom_device_maps_entities_individually():
    devices, entities, owned = plan(
        [entity(), entity("sensor.other", "r2")], mapping={"r1": "office", "r2": "kitchen"},
    )
    assert devices == {}
    assert entities == {"light.demo": "office", "sensor.other": "kitchen"}


def test_user_cleared_owned_device_stays_cleared_after_reload():
    devices, entities, owned = plan(device_area=None, owned={"devices": {"device": "office"}}, new=False)
    assert devices == entities == {}
    devices, entities, _ = plan(device_area=None, owned=owned, new=False)
    assert devices == entities == {}


def test_deleted_target_area_is_not_recreated():
    devices, entities, _ = plan(mapping={"r1": "deleted"})
    assert devices == entities == {}


def test_entity_rename_preserves_stable_ownership_and_manual_override():
    row = dict(entity(), id="stable-id", entity_id="scene.renamed", device_id=None, area_id="office")
    _, edits, owned = plan([row], mapping={"r1": "kitchen"}, owned={"entities": {"stable-id": "office"}})
    assert edits == {"scene.renamed": "kitchen"}
    assert owned["entities"] == {"stable-id": "kitchen"}
    row["area_id"] = None
    _, edits, owned = plan([row], mapping={"r1": "kitchen"}, owned=owned)
    assert edits == {}
    row["entity_id"] = "scene.renamed_again"
    _, edits, _ = plan([row], mapping={"r1": "kitchen"}, owned=owned)
    assert edits == {}


def test_modern_device_with_only_config_entry_id_is_moved():
    module = mapping_module()
    def devices(owner):
        return module.plan_mapping("entry", [entity()], [{"id": "device", "area_id": None, "config_entry_id": owner}],
                                   {"r1": "r1"}, {"r1": "office"}, {"office"}, {}, {"device"})[0]
    assert devices("entry") == {"device": "office"}
    assert devices("foreign") == {}


def test_room_lookup_uses_ids_for_controls_states_and_subcontrols():
    rooms = mapping_module().room_index({"controls": {
        "controller": {"uuidAction": "controller", "room": "r1", "states": {"state": "state-id"},
                       "subControls": {"controller/child": {"uuidAction": "controller/child"}}},
    }})
    assert rooms == {"controller": "r1", "state-id": "r1", "controller/child": "r1"}


PARAMETER = dict(entity("number.demo_duration", "connector"), created=1000.0, modified=1000.0)


def test_parameter_without_a_known_room_follows_its_device():
    # Wired by the user in Config, or the program download failed: no room, but no reason to split the device.
    devices, entities, owned = plan([entity(), PARAMETER], device_area="office", mapping={"r1": "kitchen"},
                                    owned={"devices": {"device": "office"}}, new=False)
    assert devices == {"device": "kitchen"}
    assert entities == {}
    assert owned["devices"] == {"device": "kitchen"}
    assert plan([PARAMETER]) == ({}, {}, {"devices": {}, "entities": {}, "overridden_devices": [], "overridden_entities": []})


def test_own_entity_area_is_released_once_the_device_is_one_unit():
    # 1.8.5 put named entities into the area one by one; a later manual move of the device must move them too.
    devices, entities, owned = plan([dict(entity(), area_id="office"), dict(entity("light.manual"), area_id="kitchen")],
                                    owned={"entities": {"light.demo": "office"}}, new=False)
    assert devices == {"device": "office"}
    assert entities == {"light.demo": None}
    assert owned["entities"] == {} and owned["overridden_entities"] == []


def heal(entities, devices, owned, mapping=None, room_areas=None):
    return mapping_module().heal_mapping("entry", entities, devices, {"r1": "r1", "connector": "r1"},
                                         mapping or {"r1": "kitchen"}, room_areas or {"r1": "loxone-area"}, owned)


def device(area_id, created=1000.0, modified=1000.0):
    return {"id": "device", "area_id": area_id, "config_entry_id": "entry", "created": created, "modified": modified}


def test_heal_drops_overrides_no_user_can_have_made():
    rows = [dict(entity("light.nameless"), nameless=True, created=1000.0, modified=9000.0),
            dict(entity("light.untouched"), nameless=False, created=1000.0, modified=1000.4),
            dict(entity("light.cleared"), nameless=False, created=1000.0, modified=9000.0),
            dict(entity("light.moved"), area_id="office", nameless=False, created=1000.0, modified=1000.4)]
    owned = heal(rows, [device(None)], {"overridden_entities": [r["entity_id"] for r in rows]})
    assert owned["overridden_entities"] == ["light.cleared", "light.moved"]


def test_heal_records_edits_which_were_made_but_not_saved():
    stale = {"devices": {"device": "office"}, "entities": {"light.demo": "office"}}
    healed = heal([dict(entity(), area_id="kitchen")], [device("kitchen")], stale)
    assert healed["devices"] == {"device": "kitchen"} and healed["entities"] == {"light.demo": "kitchen"}
    # Moved anywhere else, or recorded as an override: may be the user's choice.
    assert heal([dict(entity(), area_id="bath")], [device("bath")], stale)["devices"] == {"device": "office"}
    overridden = {"overridden_devices": ["device"], "overridden_entities": ["light.demo"]}
    healed = heal([dict(entity(), area_id="kitchen")], [device("kitchen")], overridden)
    assert healed["overridden_devices"] == ["device"] and healed["overridden_entities"] == ["light.demo"]


def test_heal_takes_over_only_the_area_1_8_5_created_with_a_parameter_device():
    def healed(area, parameter=PARAMETER, **stamps):
        return heal([parameter], [device(area, **stamps)], {"devices": {"other": "x"}})["devices"]
    assert healed("loxone-area") == {"other": "x", "device": "loxone-area"}
    assert healed("office") == {"other": "x"}                                       # chosen by the user
    assert healed("loxone-area", modified=9000.0) == {"other": "x"}                 # edited later
    assert healed("loxone-area", dict(PARAMETER, created=9000.0)) == {"other": "x"}  # older than parameters
    assert healed("loxone-area", dict(entity("light.x", "connector"), created=1000.0)) == {"other": "x"}
