"""Decoded receiver with hardware-locked controls and owner-supplied material."""

import re

import esphome.codegen as cg
import esphome.config_validation as cv
import esphome.final_validate as fv
from esphome.components import binary_sensor, ble_client, sensor, text_sensor
from esphome.const import CONF_ID

DEPENDENCIES = ["esp32"]
AUTO_LOAD = ["sensor", "text_sensor", "binary_sensor", "preferences"]
ns = cg.esphome_ns.namespace("inateck_wallbox_receiver")
ReceiverComponent = ns.class_("ReceiverComponent", cg.Component)


def aes_material(value):
    value = cv.string_strict(value)
    if not re.fullmatch(r"[0-9a-fA-F]{32}", value):
        raise cv.Invalid("Expected exactly 32 hexadecimal characters")
    return value


def validate_keys(config):
    ids = [row["slot"] for row in config["keys"]]
    if len(set(ids)) != len(ids):
        raise cv.Invalid("Each AES key slot may only be configured once")
    if ids and config["poll_key_slot"] not in ids:
        raise cv.Invalid("The polling key slot must be configured")
    return config


NUMBERS = {
    "power": (1, "Inateck Wallbox Ladeleistung", "W", "power", "measurement"),
    "voltage": (2, "Inateck Wallbox Spannung", "V", "voltage", "measurement"),
    "current": (3, "Inateck Wallbox Strom", "A", "current", "measurement"),
    "current_limit": (
        4,
        "Inateck Wallbox Ladestromvorgabe",
        "A",
        "current",
        "measurement",
    ),
    "temperature": (
        5,
        "Inateck Wallbox Temperatur",
        "°C",
        "temperature",
        "measurement",
    ),
    "session_energy": (6, "Inateck Wallbox Ladeenergie Sitzung", "kWh", "energy", None),
    "total_energy": (
        7,
        "Inateck Wallbox Energie Zaehler",
        "kWh",
        "energy",
        "total_increasing",
    ),
    "duration": (8, "Inateck Wallbox Sitzungsdauer", "s", "duration", "measurement"),
}
schema = {
    cv.Required("mac_address"): cv.mac_address,
    cv.Required("ble_client_id"): cv.use_id(ble_client.BLEClient),
    cv.GenerateID(): cv.declare_id(ReceiverComponent),
    cv.Optional("keys", default=[]): cv.ensure_list(
        {
            cv.Required("slot"): cv.int_range(min=0, max=23),
            cv.Required("key"): aes_material,
            cv.Required("iv"): aes_material,
        }
    ),
    cv.Optional("poll_key_slot", default=0): cv.int_range(min=0, max=23),
    cv.Optional(
        "status", default={"name": "Inateck Wallbox Betriebsstatus"}
    ): text_sensor.text_sensor_schema(),
    cv.Optional(
        "receiver_status", default={"name": "Inateck Wallbox Empfaengerstatus"}
    ): text_sensor.text_sensor_schema(entity_category="diagnostic"),
    cv.Optional(
        "energy_status", default={"name": "Inateck Wallbox Energie Erfassung"}
    ): text_sensor.text_sensor_schema(entity_category="diagnostic"),
    cv.Optional(
        "connection", default={"name": "Inateck Wallbox BLE Verbindung"}
    ): binary_sensor.binary_sensor_schema(device_class="connectivity"),
    cv.Optional(
        "energy_problem", default={"name": "Inateck Wallbox Energie Datenqualitaet"}
    ): binary_sensor.binary_sensor_schema(
        device_class="problem", entity_category="diagnostic"
    ),
    cv.Optional(
        "reply_age", default={"name": "Inateck Wallbox Letzte gültige Antwort Alter"}
    ): sensor.sensor_schema(
        unit_of_measurement="s", device_class="duration", entity_category="diagnostic"
    ),
}
for key, (_, name, unit, device_class, state_class) in NUMBERS.items():
    kwargs = {
        "unit_of_measurement": unit,
        "device_class": device_class,
        "accuracy_decimals": 3 if unit == "kWh" else 1,
    }
    if state_class:
        kwargs["state_class"] = state_class
    schema[cv.Optional(key, default={"name": name})] = sensor.sensor_schema(**kwargs)
CONFIG_SCHEMA = cv.All(
    cv.Schema(schema).extend(cv.COMPONENT_SCHEMA),
    validate_keys,
    cv.only_with_framework("esp-idf"),
)


def final_validate(config):
    api = fv.full_config.get().get("api", {})
    if not api.get("encryption", {}).get("key"):
        raise cv.Invalid("Receiver provisioning requires encrypted native API")
    client = fv.get_declaring_config(config["ble_client_id"])
    if str(client["mac_address"]) != str(config["mac_address"]):
        raise cv.Invalid("Provisioning target must match the bound BLE client MAC")
    return config


FINAL_VALIDATE_SCHEMA = final_validate


async def to_code(config):
    var = cg.new_Pvariable(config[CONF_ID])
    await cg.register_component(var, config)
    parent = await cg.get_variable(config["ble_client_id"])
    cg.add(var.attach_writer(parent))
    cg.add(var.set_target_mac(str(config["mac_address"]).replace(":", "").lower()))
    cg.add(var.set_poll_key_slot(config["poll_key_slot"]))
    for row in config["keys"]:
        cg.add(var.add_key(row["slot"], row["key"], row["iv"]))
    for key, (index, *_) in NUMBERS.items():
        value = await sensor.new_sensor(config[key])
        cg.add(var.set_sensor(index, value))
    for key in ("status", "receiver_status", "energy_status"):
        value = await text_sensor.new_text_sensor(config[key])
        cg.add(getattr(var, "set_" + key)(value))
    for key in ("connection", "energy_problem"):
        value = await binary_sensor.new_binary_sensor(config[key])
        cg.add(getattr(var, "set_" + key)(value))
    value = await sensor.new_sensor(config["reply_age"])
    cg.add(var.set_reply_age(value))
