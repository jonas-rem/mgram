Sequence diagrams
=================

A sequence diagram shows the messages between participants in the order in
which they occur: participants side by side, time from top to bottom. It is
the UML notation for protocols, handshakes and the calls between software
components or devices.

When to use it
--------------

Use a sequence diagram when the order of messages in time matters: a
connection setup, a firmware update, a request with retries and timeouts, the
calls between tasks of a firmware. Fragments show alternatives (``alt``),
optional steps (``opt``), repetition (``loop``), concurrency (``par``) and an
early exit (``break``). Activation bars show which participant waits for a
reply.

Use another type when:

- the diagram shows where data goes and which trust boundaries it crosses,
  not when: use a :doc:`dfd`;
- the behaviour of one participant depends on its state more than on the
  messages, for example the modes of a power manager: use a :doc:`state`;
- one participant does most of the work alone: a sequence diagram with one
  busy lifeline and many self-messages reads worse than a flow chart or a
  list.

The type has no placer and no positions. The order of the participants in
the source sets the columns, and the order of the messages sets the rows. The
width of each gap between two lifelines follows from the labels in it, so
text is never scaled. The label of a message that spans several lifelines
sits at the middle of its arrow, or at the free place nearest to it.

Examples
--------

The sources are in ``examples/sequence/`` of the repository. All examples
show the climate sensor of the :doc:`dfd` examples: a sensor node with Bluetooth
Low Energy (BLE), a gateway and a cloud backend.

**Low complexity:** three participants, five messages, ``size small``
(360 × 300 px). The self-messages show work inside one participant.

.. multigram:: ../../examples/sequence/measurement_upload.mgram
   :caption: The sensor node sends a reading over the gateway to the cloud.

**Notes and self-messages:** notes in their own rows, beside or over a
lifeline, and an optional step.

.. multigram:: ../../examples/sequence/measure_cycle.mgram
   :caption: One measurement cycle inside the sensor node.

**Medium complexity:** four participants, a ``loop`` with an ``alt`` inside,
and activation bars that come from the calls and their replies.

.. multigram:: ../../examples/sequence/ble_backlog.mgram
   :caption: The gateway reads the backlog of the sensor node over BLE and
             repeats a record that is not confirmed.

**High complexity:** six participants, 17 messages, three fragments (one of
them nested) and a divider, ``size large`` (1100 × 720 px). It is at the
limit of ``large``: the height, not the width, is full. The flag
``highlight`` marks the bootloader as the main participant.

.. multigram:: ../../examples/sequence/ota_update.mgram
   :caption: Firmware update from the cloud to the bootloader, with signature
             check and rollback.

Notation
--------

.. multigram-catalog:: sequence
   :caption: Participants, message kinds, activations, fragments, a note, a
             delay and a reference to another sequence.

Complexity
----------

A sequence diagram grows downwards, and the size settings limit the height
more than the width:

- A row with a one-line message takes about 28 px. A fragment adds about
  50 px, each ``else`` branch about 30 px. A gap between two lifelines takes
  100 to 200 px.
- ``size small`` holds 3 participants and about 6 messages, ``medium`` about
  5 participants and 16 messages, ``large`` about 7 participants and 23
  messages. Each fragment costs about two messages.
- Split a long sequence at a phase: connection setup, transfer, reboot. The
  overview shows each phase as a ``ref`` frame over its participants, with
  ``detail=`` to the diagram of the phase.
- Leave out participants that only pass a message on. A message can cross
  lifelines; a gateway that forwards each message unchanged adds a column and
  no information.

Typical mistakes:

- A ``call`` without a ``reply``: the receiver stays active to the end. Use
  ``send`` for a message that expects no answer, such as a notification or an
  interrupt. The ``no-reply`` check reports it.
- A reply in only one branch of an ``alt``, or after the fragment: each
  branch starts with the calls that are open before the fragment, so each
  branch needs its own reply, as in UML, where each operand is complete.
- Long labels on messages between neighbours: each label widens its gap.
  Name the message (``write chunk``), and put details in a note.
- Each step as a self-message: show the work that another participant sees,
  and put the internal steps into a note or a detail diagram.
