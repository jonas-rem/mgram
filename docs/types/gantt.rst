Gantt charts and timelines
==========================

A Gantt chart shows activities as bars on a time axis, one row per task or
lane. With a numeric axis in ms, s or min it is a timeline diagram: the
timing of a measurement, a duty cycle or a protocol. With calendar dates it
is a project schedule.

When to use it
--------------

Use a Gantt chart when durations and the time between activities matter:
how long the radio is on after a measurement, how often the sensor wakes up,
which phase of an update takes the most time, which task waits for which.
Lanes put the activities of one component into one row, ``every=`` repeats a
bar, markers show deadlines, timeouts or the current date, and windows
bracket an interval or a timeout above the rows.

Use another type when:

- the order of messages between participants matters more than their
  duration: use a :doc:`sequence`;
- the behaviour depends on events and states, not on a fixed schedule: use
  a :doc:`state`;
- the chart needs resources, percent complete, a calendar with weekends or a
  critical path: use a project management tool. multigram has none of them.

The type has no placer and no positions. The order of the statements sets
the rows, and the times set the bars. A bar starts at ``start=``, at the end
of another bar with ``after=<id>[+offset]``, at the end of the deps that
point to it, or else at the end of the bar before it, so a timeline needs
few absolute times. The chart fills the width of its size setting, and the
tick distance follows from the width of the tick labels.

Examples
--------

The sources are in ``examples/gantt/`` of the repository. All examples show
the sensor node of the :doc:`dfd` examples.

**Timeline in ms:** one measurement and upload, with lanes per component,
deps and a marker for the energy budget.

.. multigram:: ../../examples/gantt/sensor_read.mgram
   :caption: The sensor node measures for 120 ms and sleeps again after
             475 ms, within the energy budget of 600 ms.

**Timeline with windows:** the upload of one image chunk over the Simple
Management Protocol (SMP), with the chunk interval and the idle timeout as
windows above the rows.

.. multigram:: ../../examples/gantt/smp_upload.mgram
   :caption: The flash write of a chunk ends after the next frame arrives,
             within the idle timeout.

**Duty cycle:** repeated bars with ``every=`` and ``count=``, and a span for
the time in which the gateway is offline.

.. multigram:: ../../examples/gantt/duty_cycle.mgram
   :caption: The sensor measures every 10 s and advertises every 20 s; the
             gateway reads the backlog after an advertisement.

**Milestones and deps:** the firmware update over the air (OTA) in minutes,
from the release to the confirmed image. Each task starts at the end of the
task before it; a dep draws the relation that matters.

.. multigram:: ../../examples/gantt/ota_update.mgram
   :caption: The transfer takes most of the update; the node confirms the
             image before the rollback timeout.

**Project schedule:** calendar dates, sections, a task that waits for two
others, the current date and the holidays as markers.

.. multigram:: ../../examples/gantt/rev_b.mgram
   :caption: The bring-up of revision B waits for the PCBs and the drivers
             and starts after the holidays.

Notation
--------

.. multigram-catalog:: gantt
   :caption: Sections, tasks, lanes with bars and milestones, repeated bars,
             deps, markers and a window.

Complexity
----------

- A row takes 28 px and a section title 24 px. ``size small`` holds about 8
  rows, ``medium`` about 16, ``tall`` about 33. The width is always the width
  of the size setting.
- A bar is at least 3 px wide. On a long axis, a short bar stays visible,
  but its text goes beside it. Split a timeline with activities of a few ms
  and of minutes into an overview and a detail chart.
- The labels of markers and windows sit in a band between the axis and the
  rows. A marker label takes about 17 px, a window about 26 px. A note that
  overlaps a note before it goes one line lower, so overlapping windows make
  the band higher.
- Each dep adds a line through the rows between its ends. Draw only the
  relations that the reader must see; ``after=`` sets a start without a
  line.

Typical mistakes:

- Two bars of one lane at the same time: the ``row-overlap`` check reports
  them. Start the second one with ``after=``, or give it a lane of its own.
- A bar text that is wider than the bar and has a neighbour on both sides:
  the ``bar-text`` check reports it. Shorten the text, or put the label on
  the row (a task) instead of on the bar.
- ``end=`` read as the last day: ``end=2026-12-04`` ends at the start of
  that day. Use ``dur=`` for a number of days or weeks.
- A dep to a bar with its own ``start=`` that lies before the end of the
  source: the ``dep-order`` check reports it.
