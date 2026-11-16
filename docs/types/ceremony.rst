Security ceremonies
===================

A security ceremony shows who, people and devices, passes what to whom
across trust zones: lanes side by side, messages from top to bottom, in the
order of the source. It is the notation of Carlson and Ellison for the human
steps of a security protocol, and it belongs to a threat model next to a
:doc:`dfd`.

When to use it
--------------

Use a ceremony when people take part in a protocol: a technician scans a
key, a user reads a code from a display, an operator confirms a pairing.
Each person is a lane (``human``), and what a person reads, carries or types
is a message. A zone is a dashed frame around neighbouring lanes that share
one trust boundary; a lane outside a zone is a party of its own.

Use another type when:

- calls, replies, activations or fragments matter: use a :doc:`sequence`;
- the diagram shows where data goes and which boundaries it crosses, not in
  which order: use a :doc:`dfd`.

The layout is that of the sequence diagram. The type has no placer and no
positions; the source order sets the columns and the rows. The lanes of a
zone are neighbours, because the zone encloses them in the source.

Examples
--------

The source is in ``examples/ceremony/`` of the repository. It shows the
climate sensor of the :doc:`dfd` examples: a sensor node with Bluetooth Low
Energy (BLE), a phone app and a cloud backend.

.. multigram:: ../../examples/ceremony/commissioning.mgram
   :caption: Only the technician ties a sensor node to its room.

Notation
--------

.. multigram-catalog:: ceremony
   :caption: Lanes, a person, two trust zones, messages, a note and a
             divider.

Rules
-----

- A person who carries or checks something is a lane (``human``), and what
  they read or type is a message: the human steps are why the ceremony is
  drawn.
- A zone groups lanes that share one trust boundary; a single party needs
  none. Zones do not nest, so a lane has one zone.
- A message names what is passed, a noun ("Device key"), not a verb
  ("send"). A ``note`` says what a person must know or check.
- Beyond 15 messages, split the ceremony into phases.

Checks
------

- ``zone-label``: a zone without a label.
- ``message-label``: a message without content.
- ``message-verb``: a message labelled with a bare verb, such as ``read`` or
  ``send``.
- ``messages``: more than 15 messages.
- ``unused``: a lane without messages.
