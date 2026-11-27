from halo_mqtt.config import Settings
from halo_mqtt.entities import BY_KEY, ENTITIES
from halo_mqtt.mqtt_adapter import discovery_payload, discovery_topic, state_messages

S = Settings()


def test_select_has_command_topic_and_options():
    p = discovery_payload(S, BY_KEY["pump_mode"])
    assert p["command_topic"] == "halo/pump_mode/set"
    assert p["options"] == ["Off", "Auto", "On"]
    assert p["state_topic"] == "halo/pump_mode/state"
    assert p["availability_topic"] == "halo/status"


def test_sensor_is_read_only():
    p = discovery_payload(S, BY_KEY["orp"])
    assert "command_topic" not in p
    assert p["unit_of_measurement"] == "mV"


def test_unique_ids_and_topics_do_not_collide():
    assert len({discovery_payload(S, e)["unique_id"] for e in ENTITIES}) == len(ENTITIES)
    assert len({discovery_topic(S, e) for e in ENTITIES}) == len(ENTITIES)


def test_custom_prefixes_are_respected():
    s = Settings(topic_prefix="pool", discovery_prefix="ha")
    assert discovery_topic(s, BY_KEY["ph"]) == "ha/sensor/halo_ph/config"
    assert discovery_payload(s, BY_KEY["ph"])["state_topic"] == "pool/ph/state"


def test_no_entity_state_topic_shadows_the_availability_topic():
    # halo/<key>/state must never be confused with halo/status (availability).
    assert "status" not in BY_KEY


def test_pump_speed_options():
    assert discovery_payload(S, BY_KEY["pump_speed"])["options"] == ["Low", "Medium", "High"]


def test_unreadable_values_are_published_as_unknown_not_left_stale():
    msgs = dict(state_messages("halo", {"pump_mode": "Auto", "ph": "7.5"}))
    assert msgs["halo/pump_mode/state"] == "Auto"
    assert msgs["halo/pump_speed/state"] == "None"  # no speed while Auto
    assert len(msgs) == len(ENTITIES)


def test_light_colour_offers_white_and_the_animated_options_like_any_other():
    options = discovery_payload(S, BY_KEY["light_colour"])["options"]
    assert {"White", "Rainbow", "Ocean", "Disco"} <= set(options)
    assert "Custom Colour" not in options and "Custom Pattern" not in options
