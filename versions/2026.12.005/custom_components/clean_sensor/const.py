"""Constants for the Clean Sensor (filter) integration."""

DOMAIN = "clean_sensor"
PLATFORMS = ["sensor"]
NAME = "Clean-Sensor"

ATTR_STATE_CLASS = "state_class"

CONF_NAME = "name"
CONF_SOURCE = "source_entity"
CONF_UNIT_OF_MEASUREMENT = "unit_of_measurement"
CONF_DEVICE_CLASS = "device_class"
CONF_STATE_CLASS = "state_class"
CONF_STATE_CLASS_MODE = "state_class_mode"
CONF_REJECT_ZERO = "reject_zero"
CONF_REJECT_DECREASE = "reject_decrease"
CONF_MIN_VALUE = "min_value"
CONF_MAX_VALUE = "max_value"
CONF_MAX_JUMP = "max_jump"
CONF_USE_MIN_VALUE = "use_min_value"
CONF_USE_MAX_VALUE = "use_max_value"
CONF_USE_MAX_JUMP = "use_max_jump"
CONF_CONTINUE_ON_INCREASE = "continue_on_increase"

DEFAULT_REJECT_ZERO = True
DEFAULT_REJECT_DECREASE = False
# Every limit has its own switch: off means "not checked", the number next to
# it is ignored. A limit of 0 is a real limit (e.g. "0 W or more").
DEFAULT_USE_MIN_VALUE = False
DEFAULT_USE_MAX_VALUE = False
DEFAULT_USE_MAX_JUMP = False
DEFAULT_MIN_VALUE = 0.0
DEFAULT_MAX_VALUE = 0.0
DEFAULT_MAX_JUMP = 0.0
DEFAULT_CONTINUE_ON_INCREASE = False

# "auto" means: take exactly what the source sensor provides (including none).
STATE_CLASS_MODE_AUTO = "auto"

STATE_CLASS_MODE_OPTIONS = [
    {"value": STATE_CLASS_MODE_AUTO, "label": "auto - von der Quelle uebernehmen"},
    {"value": "total_increasing", "label": "total_increasing - Zaehler (nur steigend)"},
    {"value": "total", "label": "total - Summe"},
    {"value": "measurement", "label": "measurement - Momentanwert"},
    {"value": "none", "label": "keine - keine Langzeitstatistik"},
]

CONFIG_ENTRY_VERSION = 3

STATUS_OK = "ok"
STATUS_HELD = "held"
STATUS_WAITING = "waiting"

REASON_INVALID = "invalid"
REASON_ZERO = "zero"
REASON_RANGE = "range"
REASON_DECREASE = "decrease"
REASON_JUMP = "jump"
REASON_OFFSET = "offset"
REASON_GAP = "gap"
