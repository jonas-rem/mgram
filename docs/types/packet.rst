Packet and register layouts
===========================

A packet diagram shows the fields of a protocol header, a record or a
register as cells of a width in bits, in the style of the header figures of
the RFCs. The fields follow each other from left to right and wrap into rows
of 32 bits, or of the width that ``ruler width=`` sets.

When to use it
--------------

Use a packet diagram when the position and width of each field matter: a
protocol header, a record in flash, the payload of a radio frame, the bits
of a register. A bit ruler above the first row numbers the bits, and the
byte offset of each row stands at its left. The flag ``msb`` numbers the
bits from the row width minus 1 down to 0, as in the register maps of a
datasheet.

Use another type when:

- the order of the messages of a protocol matters, not their layout: use a
  :doc:`sequence`;
- the timing of the frames matters: use a :doc:`gantt`;
- the reader needs the values of a field, an enumeration or a checksum
  algorithm: write a table. multigram does not decode values.

The type has no placer and no positions. The order of the statements sets
the order of the fields. A field that crosses the end of a row continues in
the next row, with dashed sides at the break and its text in its widest
part. A variable field (``var``), for example options or a payload, takes
the rest of its row and has zig-zag sides; the offsets after it are not
known and do not show. A text that does not fit across a narrow cell, for
example a 1-bit flag, turns by 90°. Reserved fields are hatched.

Examples
--------

The sources are in ``examples/packet/`` of the repository.

**TCP header:** after RFC 9293, with the eight 1-bit flags, the options and
the payload as variable fields, and sections.

.. multigram:: ../../examples/packet/tcp.mgram
   :caption: The TCP header has 20 bytes without options; the data offset
             gives its length in 32-bit words.

**IPv4 header:** after RFC 791, with DSCP and ECN (RFC 2474, RFC 3168) in
place of the type of service, and a reserved flag bit.

.. multigram:: ../../examples/packet/ipv4.mgram
   :caption: The IPv4 header has 20 bytes without options.

**Byte-sized fields in 16-bit rows:** the advertising PDU of Bluetooth Low
Energy (BLE). The 6-byte address continues over three rows.

.. multigram:: ../../examples/packet/ble_adv.mgram
   :caption: An ADV_IND PDU: a 2-byte header, the advertiser address and
             up to 31 bytes of advertising data.

**Register:** the GPIO register ``PIN_CNF[n]`` of the nRF52, with ``msb``
numbering and without offsets.

.. multigram:: ../../examples/packet/pin_cnf.mgram
   :caption: Direction, input buffer, pull, drive strength and sense of one
             pin; the other bits are reserved.

Notation
--------

.. multigram-catalog:: packet
   :caption: Fields, a field across two rows, 1-bit fields, a reserved
             field, variable fields and sections.

Complexity
----------

- The rows fill the width of the size setting, at most 48 px per bit. With
  ``size medium`` and 32 bits, a bit is about 20 px wide; sections at the
  right take some of the width.
- A row takes 36 px, or up to 72 px when a turned text needs it. ``size
  medium`` holds about 13 rows, ``tall`` about 26.
- With ``size small``, a bit of a 32-bit row is less than 10 px wide, too
  narrow for a 1-bit field. Use ``ruler width=16`` or a larger size.

Typical mistakes:

- A name that is too long for its cell: the ``field-text`` check reports
  it. Use the abbreviation of the specification (``DOffset``, ``RFU``), and
  give the full name in the caption.
- Forgotten padding: the ``length`` check reports fixed fields that do not
  end at a byte boundary before a variable field or at the end, and a
  register (``msb``) that does not fill its last row. Its fix gives the
  ``reserved bits=`` that are missing.
- Fields in the wrong order for ``msb``: with ``msb``, write the field with
  the highest bits first.
