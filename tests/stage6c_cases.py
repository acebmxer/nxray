"""Case-table rows for the settings added in stage 6c (#174), one table per page.

The lines are written out here, not worked out from the code, so a changed template shows up
as a failing row.
"""

from __future__ import annotations

# (values typed, the line sent, the line that removes it), as the OSPF test reads them. Both of
# the OSPF scopes share their settings, so the process's form has these too.
OSPF_VRF_MORE = {
    "capability_vrf_lite": ({}, "capability vrf-lite", "no capability vrf-lite"),
    "down_bit_ignore": ({}, "down-bit-ignore", "no down-bit-ignore"),
    "domain_tag": ({"tag_value": "5"}, "domain-tag 5", "no domain-tag"),
    "domain_id": (
        {"domain": "192.0.2.1", "secondary": "secondary"},
        "domain-id 192.0.2.1 secondary",
        "no domain-id 192.0.2.1 secondary",
    ),
    "domain_id_null": ({}, "domain-id null", "no domain-id null"),
    "domain_id_type": (
        {"id_type": "0005", "value": "0a000001"},
        "domain-id type 0005 value 0a000001",
        "no domain-id type 0005 value 0a000001",
    ),
}
