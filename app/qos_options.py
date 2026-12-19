"""Options of QoS lines the QoS page already sent without them (#175): the full ``police`` line
(burst, a second rate, the marking actions), ``shape`` in bits or packets per second, more
``queue-limit`` units, the ``table`` form of ``set cos|dscp|precedence``, ``pause pfc-cos ...
receive``, ``no-stats`` on an applied policy, a class put before another, and a policy-map that
stops at the first class that matches (``match-first``).

They are written from the switch's own command list (``show cli list recurse`` in the QoS
configuration modes, NX-OS 9.3(16)). Nothing here is tried on a switch: the switch refuses a
line it does not take at that place and its reason is shown.
"""

from __future__ import annotations

from app.protocols import Field, Scope, Setting

LONG = 9223372036854775807
NAME_MAX = 40

RATE_UNITS = ("bps", "kbps", "mbps", "gbps")
PEAK_UNITS = (*RATE_UNITS, "pps")
BURST_UNITS = ("bytes", "kbytes", "mbytes", "packets", "ms", "us")
CONFORM = (
    "transmit",
    "set-cos-transmit",
    "set-dscp-transmit",
    "set-prec-transmit",
    "set-qos-transmit",
)
EXCEED = ("drop", "transmit", "set dscp1 dscp2 table cir-markdown-map")
VIOLATE = ("drop", "set1 dscp3 dscp4 table1 pir-markdown-map")


def _name(key: str, label: str, hint: str = "") -> Field:
    return Field(
        key,
        label,
        "name",
        maximum=NAME_MAX,
        hint=hint or f"Up to {NAME_MAX} letters, digits, '.', '_' or '-'",
    )


def _long(key: str, label: str, hint: str = "", optional: bool = False) -> Field:
    return Field(key, label, "int", 0, LONG, hint=hint, optional=optional)


def _unit(key: str, label: str, choices: tuple[str, ...], optional: bool = False) -> Field:
    return Field(key, label, "choice", choices=choices, optional=optional)


def _police_check(values: dict[str, str]) -> None:
    if values.get("be") and not values.get("pir"):
        raise ValueError("an excess burst needs a peak rate")
    for name, unit in (("burst", "burst_unit"), ("pir", "pir_unit"), ("be", "be_unit")):
        if bool(values.get(name)) != bool(values.get(unit)):
            raise ValueError("give the size and its unit together")
    conform, value = values["conform"], values.get("conform_value", "")
    if conform == "transmit":
        if value:
            raise ValueError("transmit takes no value")
        return
    if not value:
        raise ValueError(f"{conform} needs a value")
    if conform in ("set-cos-transmit", "set-qos-transmit"):
        if not value.isdigit() or not 0 <= int(value) <= 7:
            raise ValueError(f"{conform} takes a number from 0 to 7")
    elif conform == "set-dscp-transmit":
        if not (value.isdigit() and int(value) <= 63) and not value.isalnum():
            raise ValueError("set-dscp-transmit takes a number from 0 to 63 or a name such as af11")
    elif not value.isalnum():
        raise ValueError("set-prec-transmit takes a number from 0 to 7 or a name such as flash")


_MARK = "Mark the traffic"
_LIMIT = "Limit"

POLICY_CLASS_OPTIONS: tuple[Setting, ...] = (
    Setting(
        "police_full",
        "Limit the rate (burst, peak rate, marking)",
        "police cir {rate} {unit}[ bc {burst} {burst_unit}][ pir {pir} {pir_unit}]"
        "[ be {be} {be_unit}] conform {conform}[ {conform_value}][ exceed {exceed}]"
        "[ violate {violate}]",
        (
            _long("rate", "Committed rate"),
            _unit("unit", "Unit", RATE_UNITS),
            _long("burst", "Committed burst", optional=True),
            _unit("burst_unit", "Burst unit", BURST_UNITS, optional=True),
            _long("pir", "Peak rate", "Needed for a second rate", optional=True),
            _unit("pir_unit", "Peak unit", PEAK_UNITS, optional=True),
            _long("be", "Excess burst", "Needs a peak rate", optional=True),
            _unit("be_unit", "Excess burst unit", BURST_UNITS, optional=True),
            _unit("conform", "Within the rate", CONFORM),
            Field(
                "conform_value",
                "Value to mark with",
                "name",
                maximum=NAME_MAX,
                optional=True,
                hint="A CoS or QoS group 0 to 7, a DSCP 0 to 63 or name, a precedence",
            ),
            _unit("exceed", "Over the committed rate", EXCEED, optional=True),
            _unit("violate", "Over the peak rate", VIOLATE, optional=True),
        ),
        group=_LIMIT,
        help="A committed rate, with its burst, and a peak rate with its excess burst. What "
        "is within the rate can be marked on its way; what is over a rate is dropped or "
        "marked down. To remove it, type the same line again.",
        check=_police_check,
    ),
    *(
        Setting(
            key,
            label,
            line,
            (_name("table", "Table-map", "A table-map made on this page"),),
            group=_MARK,
            help=f"The value is taken from the packet's own, through a table-map. {explain}",
        )
        for key, label, line, explain in (
            (
                "set_cos_table",
                "Set CoS from a table",
                "set cos cos table {table}",
                "Re-marks the 802.1p priority.",
            ),
            (
                "set_dscp_table",
                "Set DSCP from a table",
                "set dscp dscp table {table}",
                "Re-marks the DSCP value.",
            ),
            (
                "set_dscp_mpls_table",
                "Set DSCP from the MPLS label's bits, through a table",
                "set dscp mpls-exp-imposition table {table}",
                "Takes the experimental bits of the label.",
            ),
            (
                "set_precedence_table",
                "Set IP precedence from a table",
                "set precedence precedence table {table}",
                "Re-marks the IP precedence.",
            ),
        )
    ),
)

NETWORK_QOS_CLASS_OPTIONS: tuple[Setting, ...] = (
    Setting(
        "pause_receive_cos",
        "Pause (PFC), honour received pause",
        "pause pfc-cos {cos} receive",
        (Field("cos", "CoS", "int", 0, 7, hint="0 to 7"),),
        group="Class",
        help="Priority flow control: the class also stops sending when it receives a pause "
        "frame. Needs priority flow control on the ports too.",
        warning="Pause changes how the switch treats this traffic once the policy is applied "
        "to the system.",
    ),
)

QUEUING_CLASS_OPTIONS: tuple[Setting, ...] = (
    Setting(
        "shape_rates",
        "Shape the rate (each in its own unit)",
        "shape min {minimum} {min_unit} max {maximum} {max_unit}",
        (
            _long("minimum", "Minimum"),
            _unit("min_unit", "Minimum unit", PEAK_UNITS),
            _long("maximum", "Maximum"),
            _unit("max_unit", "Maximum unit", PEAK_UNITS),
        ),
        group="Queue",
        help="The queue is held between these rates, in bits or packets per second. To remove "
        "it, type the same values again.",
    ),
    Setting(
        "queue_limit_units",
        "Queue limit (other units)",
        "queue-limit {size} {unit}",
        (
            _long("size", "Size"),
            _unit("unit", "Unit", ("kbytes", "mbytes", "us")),
        ),
        group="Queue",
        help="How much the queue holds before it drops, in kilobytes, megabytes or "
        "microseconds. To remove it, type the same size again.",
    ),
)

_NO_STATS = "Keeps no counters for the policy."


def _no_stats(key: str, label: str, line: str) -> Setting:
    return Setting(
        key,
        label,
        line,
        (_name("policy", "Policy-map", "A policy-map made on this page"),),
        group="Apply",
        help=f"Applies the policy. {_NO_STATS} To take it off, type the same policy again.",
    )


PORT_OPTIONS: tuple[Setting, ...] = (
    _no_stats(
        "service_policy_no_stats",
        "Incoming policy, without counters",
        "service-policy type qos input {policy} no-stats",
    ),
)

SYSTEM_OPTIONS: tuple[Setting, ...] = (
    _no_stats(
        "queuing_output_no_stats",
        "Queuing policy (output), without counters",
        "service-policy type queuing output {policy} no-stats",
    ),
    _no_stats(
        "qos_input_no_stats",
        "Classification policy (input), without counters",
        "service-policy type qos input {policy} no-stats",
    ),
)

# ---- a policy-map that stops at the first class that matches ------------------------------

_POLICY = _name("policy", "Policy-map")


def _first_scope(kind: str, label: str, note: str) -> Scope:
    return Scope(
        key=f"{kind}_first",
        label=label,
        ident=(_POLICY,),
        enter=(f"policy-map type {kind} match-first {{policy}}",),
        create=True,
        create_label=f"Make a {kind} policy-map that stops at the first match",
        delete=(f"no policy-map type {kind} {{policy}}",),
        delete_warning="The switch refuses to delete one that is applied.",
        help=f"A {kind} policy-map whose traffic is given to the first class that matches and "
        f"to no other. {note}",
    )


POLICY_FIRST = _first_scope(
    "qos",
    "Policy-map that stops at the first match (mark and limit)",
    "Add its classes with the class form above.",
)
QUEUING_FIRST = _first_scope(
    "queuing",
    "Queuing policy-map that stops at the first match",
    "Add its queues with the queue form above.",
)

# ---- a class put before another ------------------------------------------------------------

CLASS_BEFORE = Scope(
    key="pclass_before",
    label="Class put before another class",
    ident=(
        _name("policy", "Policy-map"),
        _name("class", "Class-map", "A class-map made above"),
        _name("before", "Before class", "A class already in the policy-map"),
    ),
    enter=(
        "policy-map type qos {policy}",
        "class type qos {class} insert-before type qos {before}",
    ),
    create=True,
    create_label="Add a class before another class of a policy-map",
    delete=("policy-map type qos {policy}", "no class type qos {class}"),
    delete_warning="The class and what it does are removed from the policy-map.",
    help="Traffic is given to the first class that matches it, top down; this puts the new "
    "class above one that is already there instead of at the end.",
)

QUEUING_BEFORE = Scope(
    key="qclass_before",
    label="Queue put before another queue",
    ident=(
        _name("policy", "Policy-map"),
        _name("class", "Queue", "The switch's own queue, such as c-out-8q-q3"),
        _name("before", "Before queue", "A queue already in the policy-map"),
    ),
    enter=(
        "policy-map type queuing {policy}",
        "class type queuing {class} insert-before type queuing {before}",
    ),
    create=True,
    create_label="Add a queue before another queue of a policy-map",
    delete=("policy-map type queuing {policy}", "no class type queuing {class}"),
    delete_warning="The queue's settings are removed from the policy-map.",
    help="Puts the queue above one that is already in the policy-map instead of at the end.",
)

SCOPES = (POLICY_FIRST, QUEUING_FIRST, CLASS_BEFORE, QUEUING_BEFORE)
