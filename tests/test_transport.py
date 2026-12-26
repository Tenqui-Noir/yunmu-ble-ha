"""Offline transport behavior tests: BLE subscription, one write, cleanup."""

import asyncio
import importlib.util
import sys
from pathlib import Path
from types import ModuleType, SimpleNamespace

import pytest

INTEGRATION_DIR = Path(__file__).resolve().parents[1] / "custom_components" / "yunmu_ble"
SUCCESS_RESPONSE = bytes.fromhex("909181F091A65F9191A71B919B7C7190919FBC46")


def load_transport(monkeypatch, client):
    """Load the transport with fake Bleak imports, never load Home Assistant."""
    fake_bleak = ModuleType("bleak")
    fake_bleak.BleakClient = type("BleakClient", (), {})
    fake_backends = ModuleType("bleak.backends")
    fake_device = ModuleType("bleak.backends.device")
    fake_device.BLEDevice = type("BLEDevice", (), {})
    fake_connector = ModuleType("bleak_retry_connector")

    async def connect(*args, **kwargs):
        assert kwargs["max_attempts"] == 1
        return client

    fake_connector.establish_connection = connect
    for name, mod in (
        ("bleak", fake_bleak),
        ("bleak.backends", fake_backends),
        ("bleak.backends.device", fake_device),
        ("bleak_retry_connector", fake_connector),
    ):
        monkeypatch.setitem(sys.modules, name, mod)

    package_name = "_test_yunmu_ble"
    package = ModuleType(package_name)
    package.__path__ = [str(INTEGRATION_DIR)]
    monkeypatch.setitem(sys.modules, package_name, package)

    def load_file(name):
        full_name = f"{package_name}.{name}"
        spec = importlib.util.spec_from_file_location(full_name, INTEGRATION_DIR / f"{name}.py")
        assert spec and spec.loader
        mod = importlib.util.module_from_spec(spec)
        monkeypatch.setitem(sys.modules, full_name, mod)
        spec.loader.exec_module(mod)
        return mod

    load_file("const")
    load_file("protocol")
    return load_file("transport")


class FakeClient:
    def __init__(self, send_notify=True, response_payload=SUCCESS_RESPONSE, notify_delay=0):
        self.is_connected = True
        self.send_notify = send_notify
        self.response_payload = response_payload
        self.notify_delay = notify_delay
        self.events = []
        self.callback = None

    async def start_notify(self, uuid, callback):
        self.events.append("start_notify")
        self.callback = callback

    async def write_gatt_char(self, uuid, data, response):
        self.events.append(("write", bytes(data), response))
        if self.send_notify:
            def notify():
                self.callback(None, bytearray(self.response_payload))

            asyncio.get_running_loop().call_later(self.notify_delay, notify)

    async def stop_notify(self, uuid):
        self.events.append("stop_notify")

    async def disconnect(self):
        self.events.append("disconnect")
        self.is_connected = False


def test_subscribe_then_one_read_then_disconnect(monkeypatch):
    client = FakeClient()
    transport = load_transport(monkeypatch, client)
    reading = asyncio.run(
        transport.read_meter(SimpleNamespace(address="22:08:03:01:4C:54"), 0)
    )
    assert reading.remaining_kwh == 139.62
    assert client.events == [
        "start_notify",
        ("write", bytes.fromhex("D4D5D5C4DD"), False),
        "stop_notify",
        "disconnect",
    ]


def test_read_after_recharge_uses_one_request(monkeypatch):
    client = FakeClient(response_payload=bytes.fromhex("909181F391A65F9191D003919A8B3790910F547A"))
    transport = load_transport(monkeypatch, client)
    reading = asyncio.run(
        transport.read_meter(SimpleNamespace(address="22:08:03:01:4C:54"), 0)
    )
    assert reading.remaining_kwh == 167.86
    assert reading.total_kwh == 7277.18
    assert reading.candidate_recharge_count == 98
    assert sum(isinstance(x, tuple) and x[0] == "write" for x in client.events) == 1
    assert client.events[-2:] == ["stop_notify", "disconnect"]


def test_timeout_does_not_retry_write_and_disconnects(monkeypatch):
    client = FakeClient(send_notify=False)
    transport = load_transport(monkeypatch, client)
    monkeypatch.setattr(transport, "RESPONSE_TIMEOUT", 0.01)
    with pytest.raises(transport.YunmuBLEError, match="Notify"):
        asyncio.run(
            transport.read_meter(SimpleNamespace(address="22:08:03:01:4C:54"), 0)
        )
    assert sum(isinstance(x, tuple) and x[0] == "write" for x in client.events) == 1
    assert client.events[-2:] == ["stop_notify", "disconnect"]


def test_discovery_uses_rotating_ids_and_returns_the_key_that_responded(monkeypatch):
    client = FakeClient(send_notify=False)
    transport = load_transport(monkeypatch, client)
    attempts = []

    async def fake_read(session, msg_id, xor_key):
        attempts.append(("known", msg_id, xor_key))
        raise TimeoutError

    async def fake_attempt(session, msg_id, xor_key):
        attempts.append(("unknown", msg_id, xor_key))
        if xor_key == 0:
            return SimpleNamespace(tx_msg_id=msg_id)
        raise TimeoutError

    monkeypatch.setattr(transport._Session, "read", fake_read)
    monkeypatch.setattr(transport._Session, "attempt", fake_attempt)
    discovered, key = asyncio.run(
        transport.discover_meter_key(SimpleNamespace(address="22:08:03:01:4C:54"), 0xFE)
    )
    assert discovered.tx_msg_id == 1
    assert key == 0
    assert attempts == [
        ("known", 0xFE, 0xD5),
        ("known", 0xFF, 0xAA),
        ("known", 0, 0x3E),
        ("unknown", 1, 0),
    ]
    assert client.events == ["start_notify", "stop_notify", "disconnect"]


def test_known_key_waits_full_read_timeout_before_discovery_succeeds(monkeypatch):
    client = FakeClient(notify_delay=0.02)
    transport = load_transport(monkeypatch, client)
    monkeypatch.setattr(transport, "KEY_PROBE_TIMEOUT", 0.001)
    monkeypatch.setattr(transport, "RESPONSE_TIMEOUT", 0.1)

    reading, key = asyncio.run(
        transport.discover_meter_key(SimpleNamespace(address="22:08:03:01:4C:54"))
    )

    assert reading.tx_msg_id == 0
    assert key == 0xD5
    writes = [event for event in client.events if isinstance(event, tuple)]
    assert len(writes) == 1
    assert writes[0][1] == bytes.fromhex("D4D5D5C4DD")


def test_unknown_key_probe_accepts_response_after_450ms(monkeypatch):
    client = FakeClient(send_notify=False)
    transport = load_transport(monkeypatch, client)
    known_attempts = []
    unknown_attempts = []

    async def timeout_known_key(session, msg_id, xor_key):
        known_attempts.append((msg_id, xor_key))
        raise TimeoutError

    async def delayed_unknown_key(session, msg_id, xor_key):
        unknown_attempts.append((msg_id, xor_key))
        if xor_key == 0:
            await asyncio.sleep(0.6)
            return SimpleNamespace(tx_msg_id=msg_id)
        raise TimeoutError

    monkeypatch.setattr(transport._Session, "read", timeout_known_key)
    monkeypatch.setattr(transport._Session, "attempt", delayed_unknown_key)
    reading, key = asyncio.run(
        transport.discover_meter_key(SimpleNamespace(address="22:08:03:01:4C:54"))
    )

    assert transport.KEY_PROBE_TIMEOUT == 1.0
    assert len(known_attempts) == 3
    assert unknown_attempts == [(3, 0)]
    assert reading.tx_msg_id == 3
    assert key == 0


def test_exhausted_discovery_reports_the_next_id_after_full_wrap(monkeypatch):
    client = FakeClient(send_notify=False)
    transport = load_transport(monkeypatch, client)
    attempts = []

    async def fake_read(session, msg_id, xor_key):
        attempts.append((msg_id, xor_key))
        raise TimeoutError

    async def fake_attempt(session, msg_id, xor_key):
        attempts.append((msg_id, xor_key))
        raise TimeoutError

    monkeypatch.setattr(transport._Session, "read", fake_read)
    monkeypatch.setattr(transport._Session, "attempt", fake_attempt)
    with pytest.raises(transport.KeyDiscoveryError) as raised:
        asyncio.run(
            transport.discover_meter_key(
                SimpleNamespace(address="22:08:03:01:4C:54"), 0xFE
            )
        )
    assert len(attempts) == 256
    assert [msg_id for msg_id, _ in attempts[:3]] == [0xFE, 0xFF, 0]
    assert attempts[-1][0] == 0xFD
    assert raised.value.next_tx_msg_id == 0xFE
    assert client.events[-2:] == ["stop_notify", "disconnect"]
