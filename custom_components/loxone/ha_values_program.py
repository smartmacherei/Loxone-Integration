"""Weg 3: HA values as one virtual UDP input in the gateway program (HA-free).

The input and its commands live under the VirtualInCaption of the gateway
Miniserver (or of the only Miniserver). Clients reach them like any gateway
input; Loxone Config creates the Memory proxies itself once the user wires
them. Object identities are deterministic, so project and partial agree.
"""
import re
import uuid
import xml.etree.ElementTree as ET

from .block_parameters import document_id
from .udp_errors import coded_error
from .udp_program import _append, _span, stamp_document

PORT = 55556
TITLE = "Home Assistant - HA nach Loxone (UDP)"
# Name up to 1.8.1: still adopted and renamed on the next rebuild.
LEGACY_TITLES = {"HA Werte"}
INAME = "HAV"
KEY = re.compile(r"[a-z0-9_]+\.[a-z0-9_]+(?:\.[a-z0-9_]+)?")


def _key_of(check):
    """Entity key a recognition text belongs to: the text before the first "=", if it is a key."""
    head = (check or "").split("=", 1)[0]
    return head if KEY.fullmatch(head) else None


def _check_for(entry):
    """Every value, on/off included, is an analog command with the value placeholder.

    Measured on a real Miniserver: a digital command with ``<key>=\\v`` never fires, and one with
    ``<key>=1`` only pulses, so Loxone never holds the state. An analog command keeps 0 or 1.
    """
    return entry["key"] + "=\\v"


def _carries_value(command):
    """An analog command with the value placeholder; anything else never holds the entity's value."""
    return command.get("Analog") == "true" and "\\v" in command.get("Check", "")


def _own_digital(commands, key, own_id):
    """The digital command an earlier release wrote for ``key``, else ``None``.

    Its text is ``=\\v`` (1.8.0) or ``=1`` (1.8.1 to 1.8.4), but a user can write the same text for
    a pulse of their own. Ours has our UUID. Config may have re-created it with a new one; then it
    is ours only with our short name and while no other command carries the value.
    """
    found = [c for c in commands if c.get("Analog") != "true" and c.get("Check") in (key + "=1", key + "=\\v")]
    if any(c.get("U") == own_id or _carries_value(c) for c in commands):
        return next((c for c in found if c.get("U") == own_id), None)
    return next((c for c in found if re.fullmatch(INAME + r"\d+", c.get("IName") or "")), None)


def _uid(doc_id, label):
    value = uuid.uuid5(uuid.NAMESPACE_URL, doc_id + "/smartmacherei/havalues/" + label).hex
    return f"{value[:8]}-{value[8:12]}-{value[12:16]}-{doc_id[-16:]}"


def _managed_input(objects, input_id):
    """Our virtual UDP input, ``None`` without one.

    Config may re-create the input with a new UUID when the user edits it (e.g. switching
    commands to analog). Adopt it by title or short name.
    """
    found = next((el for el in objects if el.get("U") == input_id), None)
    if found is None:
        found = next((el for el in objects if el.get("Type") == "VirtualUdpIn"
                      and (el.get("Title") in {TITLE} | LEGACY_TITLES or el.get("IName") == INAME)), None)
    return found


def _by_key(block):
    """Commands of the input by entity key, and those without a usable one (the user's own)."""
    commands, loose = {}, []
    for command in block.findall("C") if block is not None else ():
        key = _key_of(command.get("Check"))
        if key:
            commands.setdefault(key, []).append(command)
        else:
            loose.append(command)
    return commands, loose


def pulse_keys(xml: bytes) -> set[str]:
    """Keys whose command in the managed input is still the digital one of an earlier release."""
    root = ET.fromstring(xml)
    doc_id = document_id(root)
    commands, _ = _by_key(_managed_input(list(root.iter("C")), _uid(doc_id, "input")))
    return {key for key, found in commands.items() if _own_digital(found, key, _uid(doc_id, key)) is not None}


def _caption(root):
    """VirtualInCaption of the gateway (or only) Miniserver and its program version."""
    lives = [el for el in root.iter("C") if el.get("Type") == "LoxLIVE"]
    gateway = [live for live in lives if any(el.get("Type") == "Gateway" for el in live.iter("C"))]
    if gateway:
        scope = gateway[0]
    elif len(lives) > 1 or any(el.get("Type") == "GatewayClient" for el in root.iter("C")):
        return None, None  # a client partial program: nothing to place here
    else:
        scope = lives[0] if lives else root
    captions = [el for el in scope.iter("C") if el.get("Type") == "VirtualInCaption"]
    if len(captions) != 1:
        raise ValueError("Ambiguous or missing VirtualInCaption")
    programs = [el for el in root.iter("C") if el.get("Type") == "Program"
                and (scope is root or el.get("Ref") in (None, scope.get("U")))]
    if len(programs) != 1:
        raise ValueError("Ambiguous or missing Program")
    return captions[0], programs[0].get("V")


def patch_ha_values(xml: bytes, entries, port: int = PORT, remove: bool = True) -> tuple[bytes, dict]:
    """Replace the managed input only when its command set or port differs.

    ``entries``: ``[{"key", "title", "digital"}]``. Titles a user changed in
    Config survive a rebuild, since the same key keeps the same UUID.
    ``remove=False`` keeps commands whose key is not in ``entries``.
    """
    root = ET.fromstring(xml)
    doc_id = document_id(root)
    report = {"ha_values": 0, "ha_values_changed": False}

    def uid(label):
        return _uid(doc_id, label)

    wanted = sorted(entries, key=lambda e: e["key"])
    for entry in wanted:
        if not KEY.fullmatch(entry["key"]):
            raise ValueError("Unsupported HA value key")
    input_id = uid("input")
    objects = list(root.iter("C"))
    existing = _managed_input(objects, input_id)
    if existing is not None and existing.get("Type") != "VirtualUdpIn":
        raise ValueError("Managed object was modified; refusing to overwrite it")
    report["ha_values"] = len(wanted)
    existing_commands = existing.findall("C") if existing is not None else []
    commands, loose = _by_key(existing)
    # Existing commands are found by their entity key, not by their text, and kept as they are
    # (the user may have changed title, recognition, scaling or analog in Config). Forced change:
    # the analog flag on the digital commands earlier releases wrote.
    outdated = [_own_digital(commands.get(e["key"], []), e["key"], uid(e["key"])) for e in wanted]
    outdated = [c for c in outdated if c is not None]
    keys = {e["key"] for e in wanted}
    unlisted = [c for key, found in commands.items() if key not in keys for c in found]
    # A key gets our command unless one carries its value; a digital command of the user (a pulse,
    # an option number) does not. Where the user edited ours, its UUID is taken and the edit stays.
    taken = {c.get("U") for c in existing_commands if not (remove and c in unlisted)}
    missing = {key for key in keys if uid(key) not in taken
               and not any(_carries_value(c) or c in outdated for c in commands.get(key, []))}
    # A name of an earlier release is renamed; a name the user chose in Config stays until
    # the input has to be rebuilt anyway.
    needs_title = existing is not None and existing.get("Title") in LEGACY_TITLES
    if existing is not None:
        if (existing.get("U") == input_id and existing.get("Port") == str(port) and not missing
                and not (remove and unlisted) and not outdated and not needs_title):
            return xml, report
    elif not wanted:
        return xml, report
    caption, version = _caption(root)
    if caption is None:
        return xml, {"ha_values": 0, "ha_values_changed": False}
    owned = set(existing.iter()) if existing is not None else set()
    for el in objects:
        if el in owned:
            continue
        if el.get("Type") == "VirtualUdpIn" and el.get("Port") == str(port):
            raise coded_error("HA_VALUES_PORT_IN_USE", "UDP port for HA values is used by another virtual input", ValueError)
        if (el.get("IName") or "").startswith(INAME):
            raise ValueError("Foreign object uses the HA values short name")
    block = ET.Element("C", Type="VirtualUdpIn", IName=INAME, V=version, U=input_id, Title=TITLE,
                       WF="16384", Address="", Port=str(port))
    # New commands get short names after the highest one in use, so wiring in Config
    # that refers to the existing commands stays valid.
    numbers = [int(m.group(1)) for c in existing_commands
               for m in [re.fullmatch(INAME + r"(\d+)", c.get("IName") or "")] if m]
    index = max(numbers, default=0)
    for entry in wanted:
        key = entry["key"]
        check = _check_for(entry)
        for cmd in commands.get(key, []):
            if cmd in outdated:
                cmd.set("Analog", "true")
                cmd.set("Check", check)  # an analog command needs the value placeholder
            block.append(cmd)
        if key not in missing:
            continue
        index += 1
        attrs = dict(Type="VirtualUdpInCmd", IName=f"{INAME}{index}", V=version, U=uid(key),
                     Title=entry["title"], Cl="238,238,238", Nio="2", WF="16400",
                     Check=check, Signed="true", SourceValHigh="100", DestValHigh="100",
                     MinVal="-1000000000", MaxVal="1000000000", MinChange="0", MinTime="0",
                     Analog="true")  # without this flag Config treats the command as digital
        cmd = ET.SubElement(block, "C", attrs)
        tail = uuid.uuid5(uuid.NAMESPACE_URL, doc_id + key).hex[-12:]
        ET.SubElement(cmd, "Co", K="AQ", U=uid(key + "/AQ")[:19] + "00ff" + tail)
        ET.SubElement(cmd, "Co", K="Q", U=uid(key + "/Q")[:19] + "01ff" + tail)
        ET.SubElement(cmd, "Display", Type="1", Unit="<v>" if entry.get("digital") else "<v.2>", StateOnly="true")
    if not remove:
        block.extend(unlisted)
    block.extend(loose)
    text = xml.decode("utf-8")
    if existing is not None:
        start, end = _span(text, existing.get("U"))
        text = text[:start] + text[end:]
    if wanted or not remove:
        text = _append(text, caption.get("U"), ET.tostring(block, encoding="unicode"))
    report["ha_values_changed"] = True
    return stamp_document(text, doc_id, root), report
