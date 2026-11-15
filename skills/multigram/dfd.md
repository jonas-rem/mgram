# Data flow diagrams for threat models

Domain rules for the type `dfd`, after Shostack, *Threat Modeling*.
`multigram help dfd` gives the syntax and the checks.

- Start with a context diagram: the system as one `multiprocess` and its
  external entities. Give the multiprocess `detail=<file>` and draw its
  inside as a second diagram.
- Draw a trust boundary (`boundary`) wherever the privilege, the owner or
  the trust changes: device and cloud, kernel and user space, two vendors,
  a network that an attacker can reach. Each flow that crosses a boundary is
  a place to analyse for threats, so the boundaries are the claim of most
  threat-model diagrams.
- External entities are what you do not control: people, third-party
  services, other vendors' devices. Keep them outside the boundaries of
  your system.
- A store sits inside the boundary of the process that owns it.
- The flow label names the data, and the protocol when it matters for a
  threat (`readings | MQTT/TLS`). Two directions with different data are two
  flows. The flows between two elements share one line with a head at each
  receiving end and a label row per flow; the flag `separate` draws a line
  per flow.
- Draw what the system does, not what it should do: a flow that exists but
  is unwanted is a finding of the threat model, not something to leave out.
