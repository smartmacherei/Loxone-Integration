"""Offline project integrity and transaction failure tests; no Miniserver writes."""
import base64
import errno
import importlib.util
import io
import json
import os
from pathlib import Path
import sys
import threading
import types
import xml.etree.ElementTree as ET
import zipfile

import pytest

ROOT = Path(__file__).resolve().parents[1] / "custom_components" / "loxone"
PACKAGE = "loxone_udp_test"
package = types.ModuleType(PACKAGE)
package.__path__ = [str(ROOT)]
sys.modules[PACKAGE] = package

def module(name):
    spec = importlib.util.spec_from_file_location(PACKAGE + "." + name, ROOT / (name + ".py"))
    loaded = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = loaded
    spec.loader.exec_module(loaded)
    return loaded

program = module("udp_program")
installer = module("udp_install")
U = "18f7cbc0-017a-4c94-ffffa13734b4be2f"
SOURCE = "18f7cbc0-017a-4c95-00ffa13734b4be2f"
TARGET = "/dev/udp/192.168.0.223/55555"
XML = f'''<?xml version="1.0" encoding="UTF-8"?>
<Loxone>
<C Type="Document" V="17020828" U="18f7cbc0-0000-0000-ffffa13734b4be2f" Date="2026-09-05 12:00:00" DateS="1" NumO="5">
  <!-- keep user formatting and comments -->
  <C Type="LoggerOutCaption" V="178" U="18f7cbc0-0000-0001-ffffa13734b4be2f"/>
  <C Type="Program" V="178" U="18f7cbc0-0000-0002-ffffa13734b4be2f">
    <C Type="Page" V="178" U="18f7cbc0-0000-0003-ffffa13734b4be2f" Title="Customer logic"/>
  </C>
  <C Type="DigitalIn" V="178" U="{U}" Title="Button &amp; contact">
    <IoData Visu="false"/><Display Unit="&lt;v&gt;"/><Co K="Q" U="{SOURCE}"/>
  </C>
</C>
</Loxone>'''.encode()

def archive(xml=XML):
    output = io.BytesIO()
    with zipfile.ZipFile(output, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr(zipfile.ZipInfo("sps0.LoxCC"), program.encode(xml))
        z.writestr(zipfile.ZipInfo("LoxAPP3.json"), b'{"lastModified":"2026-09-05 12:00:00","controls":{}}')
        z.writestr(zipfile.ZipInfo("permissions.bin"), b"original permissions")
        z.writestr(zipfile.ZipInfo("Emergency.LoxCC"), b"original emergency program")
        z.writestr(zipfile.ZipInfo("Music.json"), b"{}")
        z.writestr(zipfile.ZipInfo("other.bin"), b"unchanged customer data")
    return output.getvalue()

def test_boolean_u_settings_are_not_duplicate_object_ids():
    xml = XML.replace(b'<IoData Visu="false"/>',
                      b'<IoData Visu="false"/><MO U="true"/><AF U="true"/><FS U="true"/>')
    changed, report = program.patch_xml(xml, TARGET, {U})
    assert report["managed"] == 1
    assert b'<MO U="true"/><AF U="true"/><FS U="true"/>' in changed
    again, _ = program.patch_xml(changed, TARGET, {U})
    assert again == changed


def test_heartbeat_reuses_existing_second_output_without_visualization():
    heartbeat = '00000000-0000-0000-0000000000000002'
    xml = XML.replace(b'</Loxone>', f'<C Type="Second" U="{heartbeat}"><Co K="Q" U="00000000-0000-0000-0000000000000003"/></C></Loxone>'.encode())
    changed, report = program.patch_xml(xml, TARGET, {U})
    root = ET.fromstring(changed)
    messages = [e.get("On") for e in root.iter("LoggerMailer")]
    assert heartbeat + ';<v>' in messages
    assert report['managed'] == 2
    assert b'Visu="true"' not in changed


def test_milliamp_precision_is_preserved_in_logger_message():
    xml = XML.replace(b'&lt;v&gt;', b'&lt;v.3&gt;mA').replace(b'Type="DigitalIn"', b'Type="DimCurrentIn"')
    changed, _ = program.patch_xml(xml, TARGET, {U})
    assert ET.fromstring(changed).find('.//LoggerMailer').get('On') == U + ';<v.3>'


@pytest.mark.parametrize("tag", ["C", "Co"])
def test_duplicate_real_ids_still_rejected(tag):
    xml = XML.replace(b'<IoData Visu="false"/>',
                      f'<IoData Visu="false"/><{tag} U="{U.upper()}"/>'.encode())
    with pytest.raises(ValueError, match="Duplicate UUID"):
        program.patch_xml(xml, TARGET, {U})


# Config's Anlagenschema (SystemScheme) lists every placed object as <SObj U="..."> with
# that object's UUID: a reference to it, not a second object with the same identity.
PROGRAM_TAG = b'<C Type="Program" V="178" U="18f7cbc0-0000-0002-ffffa13734b4be2f">'
SCHEME_PAGE = (f'<C Type="Page" V="178" U="18f7cbc0-0000-0006-ffffa13734b4be2f" Title="Heizung">'
               f'<C Type="SystemScheme" V="178" U="18f7cbc0-0000-0005-ffffa13734b4be2f" Title="Anlagenschema">'
               f'<SObjs Num="1"><SObj T="0" Px="336" Py="264" Av="true" U="{U}"/></SObjs></C></C>').encode()


def with_scheme(xml):
    assert PROGRAM_TAG in xml
    return xml.replace(PROGRAM_TAG, PROGRAM_TAG + SCHEME_PAGE)


def test_system_scheme_references_are_not_duplicate_object_ids():
    changed, report = program.patch_xml(with_scheme(XML), TARGET, {U})
    assert report["managed"] == 1
    assert SCHEME_PAGE in changed
    assert program.patch_xml(changed, TARGET, {U})[0] == changed


def test_patch_never_duplicates_an_existing_identity():
    changed, _ = program.patch_xml(XML, TARGET, {U})
    ref = next(el.get("U") for el in ET.fromstring(changed).iter("C") if el.get("Type") == "OutputRefLM")
    # A foreign object already carries the UUID the logger reference would get.
    foreign = XML.replace(PROGRAM_TAG, PROGRAM_TAG + f'<C Type="Memory" V="178" U="{ref}" Title="Fremd"/>'.encode())
    with pytest.raises(ValueError, match="Duplicate UUID in patched program"):
        program.patch_xml(foreign, TARGET, {U})


def test_archive_roundtrip_preserves_original_files_and_user_xml():
    original = archive()
    changed, report = program.prepare(original, TARGET, {U})
    assert changed != original and report["managed"] == 1
    with zipfile.ZipFile(io.BytesIO(original)) as before, zipfile.ZipFile(io.BytesIO(changed)) as after:
        for name in ("permissions.bin", "Emergency.LoxCC", "Music.json", "other.bin"):
            assert before.read(name) == after.read(name)
    _, xml = program.unpack(changed)
    assert b"<!-- keep user formatting and comments -->" in xml
    assert b'Title="Customer logic"/>' in xml
    root = ET.fromstring(xml)
    document = next(el for el in root.iter("C") if el.get("Type") == "Document")
    assert int(document.get("NumO")) == len(list(root.iter("C")))
    assert program.prepare(changed, TARGET, {U})[0] == changed


def test_config_flag_changes_do_not_trigger_reinstall():
    changed, _ = program.prepare(archive(), TARGET, {U})
    _, xml = program.unpack(changed)
    xml = xml.replace(b'WF="147456"', b'WF="42"')
    roundtrip = archive(xml)
    assert program.prepare(roundtrip, TARGET, {U})[0] == roundtrip


def test_target_or_wiring_change_updates_owned_references():
    first, _ = program.prepare(archive(), TARGET, {U})
    second, _ = program.prepare(first, TARGET.replace("223", "224"), {U})
    assert first != second
    _, xml = program.unpack(second)
    assert len([el for el in ET.fromstring(xml).iter("C") if el.get("Type") == "Logger"]) == 1
    assert program.prepare(second, TARGET.replace("223", "224"), {U})[0] == second


def test_legacy_matching_logger_reused():
    changed, _ = program.prepare(archive(), TARGET, {U})
    _, xml = program.unpack(changed)
    # Legacy/manual IDs and titles differ but their complete wiring is correct.
    root = ET.fromstring(xml)
    ids = [el.get("U") for el in root.iter("C") if el.get("Title") == program.TITLE]
    for i, value in enumerate(ids):
        xml = xml.replace(value.encode(), f"18f7cbc0-aaaa-{i:04x}-ffffa13734b4be2f".encode())
    xml = xml.replace(program.TITLE.encode(), b"Manueller Logger")
    legacy = archive(xml)
    assert program.prepare(legacy, TARGET, {U})[0] == legacy


@pytest.mark.parametrize("legacy", sorted(program.LEGACY_TITLES))
def test_previous_release_page_title_is_renamed_once(legacy):
    changed, _ = program.prepare(archive(), TARGET, {U})
    _, xml = program.unpack(changed)
    older = archive(xml.replace(program.TITLE.encode(), legacy.encode()))
    # Same managed UUIDs, old title: accepted as ours and renamed, wiring unchanged.
    renamed, _ = program.prepare(older, TARGET, {U})
    _, renamed_xml = program.unpack(renamed)
    root = ET.fromstring(renamed_xml)
    titles = {el.get("Type"): el.get("Title") for el in root.iter("C") if el.get("Type") in {"Page", "Logger"}
              and el.get("U") in {e.get("U") for e in ET.fromstring(xml).iter("C") if e.get("Title") == program.TITLE}}
    assert titles == {"Page": program.TITLE, "Logger": program.TITLE}
    assert renamed_xml.count(b"<LoggerMailer") == xml.count(b"<LoggerMailer")
    assert program.prepare(renamed, TARGET, {U})[0] == renamed  # and then it stays quiet
    foreign = archive(xml.replace(program.TITLE.encode(), b"Kundenseite"))
    with pytest.raises(ValueError):
        program.prepare(foreign, TARGET, {U})


def test_analog_flag_rewritten_by_config_does_not_trigger_an_upload():
    changed, _ = program.prepare(archive(), TARGET, {U})
    _, xml = program.unpack(changed)
    # On every save Config sets the flag from the source connector: here it adds one
    # to a digital terminal; on real projects it mostly removes ours.
    flipped = xml.replace(b'Type="OutputRefLM"', b'Type="OutputRefLM" Analog="true"')
    assert flipped != xml
    assert program.patch_xml(flipped, TARGET, {U})[0] == flipped
    assert program.patch_xml(flipped.replace(b' Analog="true"', b""), TARGET, {U})[0] == flipped.replace(b' Analog="true"', b"")


def test_owned_page_with_user_logic_is_not_deleted():
    changed, _ = program.prepare(archive(), TARGET, {U})
    _, xml = program.unpack(changed)
    xml = xml.replace(b'Type="OutputRefLM"', b'Type="Switch"')
    with pytest.raises(ValueError, match="Unmanaged content"):
        program.prepare(archive(xml), TARGET, {U})


def disconnected_reference(delete_source=True):
    xml, _ = program.patch_xml(XML, TARGET, {U})
    root = ET.fromstring(xml)
    for parent in root.iter():
        for child in list(parent):
            if child.tag == "In" or (delete_source and child.get("U") == U):
                parent.remove(child)
    return root


def test_config_deleted_source_removes_owned_disconnected_logger():
    root = disconnected_reference()
    changed, report = program.prepare(archive(ET.tostring(root)), TARGET, set())
    _, xml = program.unpack(changed)
    assert not list(ET.fromstring(xml).iter("LoggerMailer"))
    assert report["managed"] == 0
    assert program.prepare(changed, TARGET, set())[0] == changed


@pytest.mark.parametrize("change", ["keep_source", "foreign_id", "foreign_logger", "user_content"])
def test_disconnected_but_unproven_reference_is_protected(change):
    root = disconnected_reference(delete_source=change != "keep_source")
    ref = next(e for e in root.iter("C") if e.get("Type") == "OutputRefLM")
    if change == "foreign_id":
        ref.set("U", SOURCE)
    elif change == "foreign_logger":
        ref.find("LoggerMailer").set("RefLogger", SOURCE)
    elif change == "user_content":
        ET.SubElement(ref, "C", Type="Switch")
    with pytest.raises(ValueError, match="Unmanaged content"):
        program.prepare(archive(ET.tostring(root)), TARGET, set())


@pytest.mark.parametrize("size", [1, 14, 15, 16, 270, 4096])
def test_loxcc_codec(size):
    data = b"x" * size
    assert program.decode(program.encode(data)) == data


def test_corrupt_loxcc_rejected():
    encoded = bytearray(program.encode(XML))
    encoded[-1] ^= 1
    with pytest.raises(ValueError, match="checksum"):
        program.decode(bytes(encoded))


def test_newer_bare_program_blocks_old_zip():
    with pytest.raises(ValueError, match="Latest program"):
        program.newest_archive("sps_1_20260905120000.zip\nsps_2_20260906120000.LoxCC\n")
    assert program.newest_archive("sps_1_20260905120000.zip\nsps_1_20260905120000.LoxCC\n").endswith(".zip")


def test_backup_contains_complete_archive_and_openable_project(tmp_path):
    raw = archive()
    path = Path(program.backup(str(tmp_path), "sps_original.zip", raw))
    assert path.read_bytes() == raw
    assert path.with_suffix(".Loxone").read_bytes() == b"\xef\xbb\xbf" + XML
    assert json.loads(path.with_suffix(".json").read_text())["sha256"] == program.digest(raw)
    assert (tmp_path / "RESTORE.txt").is_file()
    assert program.backup(str(tmp_path), "sps_original.zip", raw) == str(path)


class FakeFTP:
    def __init__(self, client): self.client = client
    def __enter__(self): return self
    def __exit__(self, *args): return False
    def nlst(self): return list(self.client.files)
    def storbinary(self, command, handle):
        assert list(self.client.folder.glob("*.zip")), "Upload without backup"
        self.client.events.append("upload")
        self.client.files[command[5:]] = handle.read()
    def retrbinary(self, command, callback):
        callback(self.client.files[command[5:]] + (b"bad" if self.client.corrupt else b""))
    def rename(self, old, new):
        self.client.events.append("activate")
        self.client.files[new] = self.client.files.pop(old)
    def delete(self, name): self.client.files.pop(name, None)


class FakeClient:
    def __init__(self, folder):
        self.folder = folder
        self.host, self.port = "192.168.0.10", 80
        self.raw = archive()
        self.files, self.events = {}, []
        self.corrupt = self.changed = self.restart_fails = False
        self.calls = 0
        # PLC state per host, 5 (running) unless a test sets another one.
        self.plc, self.plc_queries = {}, []
    def current(self):
        self.calls += 1
        return "sps_1_20260905120000.zip", self.raw + (b"changed" if self.changed and self.calls > 1 else b"")
    def destination(self, port): return TARGET
    def plc_state(self, host, port):
        self.plc_queries.append(host)
        return self.plc.get(host, 5)
    def ftp(self):
        self.events.append("ftp")
        return FakeFTP(self)
    def get(self, path):
        assert path == "/jdev/sps/restart"
        self.events.append("restart")
        if self.restart_fails: raise OSError("restart rejected")
        return b'{"LL":{"Code":"200"}}'


def run(client):
    return installer.install(client, str(client.folder), 55555, lambda raw, xml: {U}, threading.Event())


def test_unsupported_format_names_the_found_format_and_config_version(tmp_path):
    # Issue #23: the error alone did not tell which format the project had.
    client = FakeClient(tmp_path)
    client.raw = archive(XML.replace(b'V="178"', b'V="999"')
                        .replace(b'V="17020828"', b'V="17020828" ConfigVersion="17031112"'))
    with pytest.raises(ValueError) as caught:
        run(client)
    data = caught.value.udp_failure
    assert data["code"] == "PROGRAM_FORMAT_UNSUPPORTED"
    assert data["format_details"] == {"program_formats": ["999"], "config_version": "17031112"}
    assert "999" in data["description"] and "17.3.11.12" in data["description"]
    assert "179" in data["next_check"]


def test_found_format_leaves_the_program_only_as_ascii_digits(tmp_path):
    # Python's \d also matches other scripts' digits; project text must not leave that way.
    client = FakeClient(tmp_path)
    client.raw = archive(XML.replace(b'V="178"', 'V="١٧٩"'.encode())
                        .replace(b'V="17020828"', 'V="17020828" ConfigVersion="１７０３１１１２"'.encode()))
    with pytest.raises(ValueError) as caught:
        run(client)
    data = caught.value.udp_failure
    assert data["code"] == "PROGRAM_FORMAT_UNSUPPORTED"
    assert "format_details" not in data
    text = json.dumps(data, ensure_ascii=False)
    assert "١٧٩" not in text and "１７" not in text


def fake_ftp_classes(auth_error, login_error=None):
    """FTP_TLS/FTP stand-ins; AUTH TLS fails with auth_error, login with login_error."""
    calls = []
    class Plain:
        def __init__(self, **kwargs): calls.append(type(self).__name__ + ".init")
        def connect(self, host, port): calls.append((type(self).__name__ + ".connect", port))
        def login(self, user, password):
            calls.append(type(self).__name__ + ".login")
            if login_error: raise installer.ftplib.error_perm(login_error)
        def cwd(self, path): calls.append((type(self).__name__ + ".cwd", path))
        def close(self): calls.append(type(self).__name__ + ".close")
    class Tls(Plain):
        def auth(self):
            calls.append("Tls.auth")
            if auth_error: raise installer.ftplib.error_perm(auth_error)
        def prot_p(self): calls.append("Tls.prot_p")
    return Plain, Tls, calls


@pytest.mark.parametrize("auth_error", ["500 x", "502 x", "504 x", "530 Failed", "534 x"])
def test_ftp_falls_back_to_plain_when_auth_tls_is_refused_before_login(monkeypatch, auth_error):
    # Miniserver firmware answers every command before USER/PASS with 530.
    plain, tls, calls = fake_ftp_classes(auth_error)
    monkeypatch.setattr(installer.ftplib, "FTP", plain)
    monkeypatch.setattr(installer.ftplib, "FTP_TLS", tls)
    client = installer.ProgramClient("miniserver.invalid", 80, "user", "pw")
    ftp = client.ftp()
    assert isinstance(ftp, plain) and not isinstance(ftp, tls)
    assert calls.count("Plain.login") == 1 and "Tls.login" not in calls
    assert "Tls.prot_p" not in calls
    assert ("Plain.cwd", "/prog") in calls
    # The refused TLS connection must be closed before the plain one is opened.
    assert calls.index("Tls.close") < calls.index("Plain.init")


def test_ftp_rejected_login_after_fallback_is_not_retried(monkeypatch):
    plain, tls, calls = fake_ftp_classes("530 Failed", login_error="530 Failed")
    monkeypatch.setattr(installer.ftplib, "FTP", plain)
    monkeypatch.setattr(installer.ftplib, "FTP_TLS", tls)
    with pytest.raises(installer.ftplib.error_perm):
        installer.ProgramClient("miniserver.invalid", 80, "user", "pw").ftp()
    assert calls.count("Plain.login") == 1 and calls.count("Plain.init") == 1
    assert calls[-1] == "Plain.close"


def test_installer_and_probe_use_the_same_no_tls_codes():
    assert set(module("connection_probe").NO_TLS_CODES) == set(installer._NO_TLS_CODES)


def test_ftp_uses_tls_when_auth_tls_succeeds(monkeypatch):
    plain, tls, calls = fake_ftp_classes(None)
    monkeypatch.setattr(installer.ftplib, "FTP", plain)
    monkeypatch.setattr(installer.ftplib, "FTP_TLS", tls)
    ftp = installer.ProgramClient("miniserver.invalid", 80, "user", "pw").ftp()
    assert isinstance(ftp, tls)
    assert "Tls.prot_p" in calls and "Plain.init" not in calls


def test_ftp_does_not_fall_back_on_other_auth_errors(monkeypatch):
    plain, tls, calls = fake_ftp_classes("550 x")
    monkeypatch.setattr(installer.ftplib, "FTP", plain)
    monkeypatch.setattr(installer.ftplib, "FTP_TLS", tls)
    with pytest.raises(installer.ftplib.error_perm):
        installer.ProgramClient("miniserver.invalid", 80, "user", "pw").ftp()
    assert "Plain.init" not in calls and "Tls.login" not in calls


def test_successful_transaction_and_persistent_restart_guard(tmp_path):
    client = FakeClient(tmp_path)
    assert run(client)["state"] == "restarting"
    assert client.events == ["ftp", "upload", "activate", "restart"]
    client.events.clear()
    assert run(client)["state"] == "blocked"
    assert client.events == []
    client.raw = client.files.pop("sps_new.zip")
    assert run(client)["state"] == "configured"
    assert client.events == []


def test_backup_failure_prevents_any_ftp(tmp_path, monkeypatch):
    client = FakeClient(tmp_path)
    def fail(*args): raise OSError("disk full")
    monkeypatch.setattr(installer, "backup", fail)
    with pytest.raises(OSError): run(client)
    assert client.events == []


@pytest.mark.parametrize("failure", ["corrupt", "changed", "pending", "restart_fails"])
def test_transaction_failures_do_not_leave_pending_program(tmp_path, failure):
    client = FakeClient(tmp_path)
    if failure == "pending": client.files["sps_new.zip"] = b"customer upload"
    else: setattr(client, failure, True)
    with pytest.raises(OSError): run(client)
    if failure != "restart_fails": assert "restart" not in client.events
    if failure == "pending": assert client.files == {"sps_new.zip": b"customer upload"}
    else: assert client.files == {}
    assert list(tmp_path.glob("*.zip"))


def test_stop_blocks_upload(tmp_path):
    client = FakeClient(tmp_path)
    stop = threading.Event()
    stop.set()
    result = installer.install(client, str(tmp_path), 55555, lambda raw, xml: {U}, stop)
    assert result["state"] == "stopped" and client.events == []


def test_unwired_output_is_reported_and_left_unchanged():
    xml = XML.replace(b'Type="DigitalIn"', b'Type="Actor"').replace(
        ('<Co K="Q" U="' + SOURCE + '"/>').encode(), b'<Co K="I"/>')
    raw = archive(xml)
    result, report = program.prepare(raw, TARGET, {U})
    assert result == raw
    assert report["unsupported"] == 1


def test_new_program_without_legacy_logger_gets_references():
    # Each new project is derived from its own archive, not from an earlier backup.
    xml = XML.replace(b'Title="Customer logic"', b'Title="New customer program"')
    raw = archive(xml)
    changed, report = program.prepare(raw, TARGET, {U})
    _, updated = program.unpack(changed)
    assert b'Title="New customer program"' in updated
    assert report["managed"] == 1
    assert program.prepare(changed, TARGET, {U})[0] == changed


@pytest.mark.parametrize("suffix,message", [(".zip", "read-back"), (".Loxone", "project backup"), (".json", "metadata")])
def test_backup_that_cannot_be_read_back_blocks_upload(tmp_path, monkeypatch, suffix, message):
    client = FakeClient(tmp_path)
    replace = os.replace

    def bad_disk(source, target):
        replace(source, target)
        if Path(target).suffix == suffix:
            Path(target).write_bytes(b"corrupt")
    monkeypatch.setattr(program.os, "replace", bad_disk)
    with pytest.raises(OSError, match=message):
        run(client)
    assert client.events == []


def test_concurrent_install_is_not_started(tmp_path):
    client = FakeClient(tmp_path)
    lock = threading.Lock()
    installer._LOCKS[str(tmp_path)] = lock
    with lock:
        assert run(client)["state"] == "busy"
    assert client.events == []


def test_no_change_does_not_open_ftp(tmp_path):
    client = FakeClient(tmp_path)
    client.raw = program.prepare(client.raw, TARGET, {U})[0]
    # Nothing to upload: a busy Miniserver is no reason to report a deferral.
    client.plc[client.host] = 6
    assert run(client)["state"] == "configured"
    assert client.events == [] and client.plc_queries == []


def test_miniserver_not_running_defers_upload(tmp_path):
    client = FakeClient(tmp_path)
    client.plc[client.host] = 1  # PLC booting
    result = run(client)
    assert result["state"] == "upload_deferred" and result["deferred_reason"] == "miniserver_busy"
    assert result["plc_states"] == {client.host: 1}
    assert client.events == [] and list(tmp_path.iterdir()) == []


@pytest.mark.parametrize("answer,expected", [
    (b'{"LL":{"control":"dev/sps/state","value":"5","Code":"200"}}', 5),
    (b'<html>garbage</html>', None),
    (ConnectionRefusedError("refused"), None),
], ids=["running", "garbage", "connection_error"])
def test_plc_state_reads_the_ll_value(monkeypatch, answer, expected):
    seen = {}

    class Connection:
        def __init__(self, host, port, timeout=None, source_address=None):
            seen.update(host=host, port=port, source_address=source_address)
        def request(self, method, path, headers):
            if isinstance(answer, Exception): raise answer
            seen.update(path=path, auth=headers["Authorization"])
        def getresponse(self): return types.SimpleNamespace(status=200, read=lambda size=-1: answer)
        def close(self): seen["closed"] = True
    monkeypatch.setattr(installer.http.client, "HTTPConnection", Connection)
    client = installer.ProgramClient("gateway.invalid", 80, "user", "pw", source_address=("10.0.0.5", 0))
    assert client.plc_state("192.168.9.20", "80") == expected
    assert (seen["host"], seen["port"], seen["source_address"]) == ("192.168.9.20", 80, ("10.0.0.5", 0))
    assert seen["closed"]
    if expected is not None:
        assert seen["path"] == "/jdev/sps/state"
        assert seen["auth"] == "Basic " + base64.b64encode(b"user:pw").decode()


def test_incomplete_archive_rejected(tmp_path):
    raw = io.BytesIO()
    with zipfile.ZipFile(raw, "w") as z:
        z.writestr("sps0.LoxCC", program.encode(XML))
    with pytest.raises(ValueError, match="Incomplete"):
        program.backup(str(tmp_path), "incomplete.zip", raw.getvalue())
    assert list(tmp_path.iterdir()) == []


def test_unverified_cleanup_is_reported(tmp_path):
    client = FakeClient(tmp_path)
    client.restart_fails = True
    ftp = FakeFTP(client)
    original_delete = ftp.delete
    def fail_pending(name):
        if name == "sps_new.zip": raise OSError("connection lost")
        original_delete(name)
    ftp.delete = fail_pending
    client.ftp = lambda: ftp
    with pytest.raises(installer.ActivationUncertainError):
        run(client)
    assert "sps_new.zip" in client.files
    assert run(client)["state"] == "blocked"


@pytest.mark.parametrize("failure,step,code", [
    ("download", "program_download", "PROGRAM_DOWNLOAD_TIMEOUT"),
    ("archive", "archive_check", "ARCHIVE_INVALID_ZIP"),
    ("format", "program_format", "PROGRAM_FORMAT_UNSUPPORTED"),
    ("destination", "udp_destination", "UDP_DESTINATION_FAILED"),
    ("corrupt", "upload_verify", "UPLOAD_SIZE_MISMATCH"),
    ("changed", "activation_verify", "SOURCE_PROGRAM_CHANGED"),
    ("restart_fails", "program_activate", "PROGRAM_ACTIVATE_FAILED"),
])
def test_failure_identifies_step_without_exposing_exception(tmp_path, failure, step, code):
    client = FakeClient(tmp_path)
    secret = "password=SECRET Authorization: Bearer TOKEN <project>PRIVATE</project>"
    def fail_download(): raise TimeoutError(secret)
    def fail_destination(port): raise RuntimeError(secret)
    if failure == "download": client.current = fail_download
    elif failure == "archive": client.raw = b"not a zip"
    elif failure == "format": client.raw = archive(XML.replace(b'V="178"', b'V="999"'))
    elif failure == "destination": client.destination = fail_destination
    else: setattr(client, failure, True)
    with pytest.raises(Exception) as caught:
        run(client)
    data = getattr(caught.value, "udp_failure", {})
    assert data.get("step") == step
    assert data.get("code") == code
    assert data.get("exception_type")
    assert data.get("timestamp")
    assert data.get("description") and data.get("next_check")
    assert "SECRET" not in json.dumps(data) and "TOKEN" not in json.dumps(data)


def test_blocked_retry_restores_original_error_from_disk(tmp_path):
    client = FakeClient(tmp_path)
    client.corrupt = True
    with pytest.raises(OSError) as caught: run(client)
    original_error = getattr(caught.value, "udp_failure", {})
    assert original_error.get("code") == "UPLOAD_SIZE_MISMATCH"
    restarted = FakeClient(tmp_path)
    result = run(restarted)
    assert result["error"] == original_error
    assert result["backup_verified"] is True
    assert restarted.events == []


@pytest.mark.parametrize("position", range(4), ids=["zip", "project", "instructions", "metadata"])
def test_full_disk_during_the_backup_does_not_block_the_next_check(tmp_path, monkeypatch, position):
    client = FakeClient(tmp_path)
    calls = []

    def full_disk(descriptor):
        calls.append(descriptor)
        if len(calls) == position + 1:
            os.ftruncate(descriptor, 10)
            raise OSError(errno.ENOSPC, "No space left on device")
    monkeypatch.setattr(program.os, "fsync", full_disk)
    with pytest.raises(OSError) as caught:
        run(client)
    assert caught.value.udp_failure["code"] == "BACKUP_WRITE_NO_SPACE"
    assert client.events == [] and not list(tmp_path.glob("*.tmp"))
    assert all(path.stat().st_size > 10 for path in tmp_path.iterdir())
    monkeypatch.undo()
    assert run(client)["state"] == "restarting"
    assert next(tmp_path.glob("*.zip")).read_bytes() == client.raw


@pytest.mark.parametrize("suffix", [".zip", ".Loxone", ".json"])
def test_truncated_backup_of_an_earlier_release_is_repaired(tmp_path, suffix):
    client = FakeClient(tmp_path)
    path = Path(program.backup(str(tmp_path), "source.zip", client.raw)).with_suffix(suffix)
    complete = path.read_bytes()
    path.write_bytes(complete[:10])
    assert run(client)["state"] == "restarting"
    if suffix == ".json":
        assert json.loads(path.read_text())["sha256"] == program.digest(client.raw)
    else:
        assert path.read_bytes() == complete
    if os.name != "nt":
        assert path.stat().st_mode & 0o777 == 0o600
