# Limitations

Mirage places canaries in eligible HTML responses and observes the requests
that come back through the proxy. Clients that reach the origin directly or
work only against APIs can miss the decoys entirely.

- **Decoy hits identify a request.** Humans reading page source, scanners, and
  automated previews can all hit a canary. Anyone who reads the page source can
  see and share the decoy paths. Agents that ignore hidden content or recognize
  the decoys may never interact with them.
- **Traffic classification is heuristic triage.** Clients can spoof user agents
  and timing or fetch browser subresources to appear human. Real clients can
  exhibit scanner-like traffic. Use the classifier's reasons and the request
  context when investigating a verdict.
- **Source IPs can group multiple clients.** NAT, shared networks, and proxies
  can merge traffic from unrelated clients into one classification. A load
  balancer in front of Mirage can make multiple clients appear to share its
  peer address.
- **TLS terminates in front of Mirage.** Use an existing TLS terminator or
  load balancer for public HTTPS. Keep the dashboard on a private interface or
  behind HTTPS because its HTTP Basic credentials require a protected transport.
- **State is local to a single proxy instance.** The SQLite canary database and
  JSONL logs live in the state directory. Replicas have no coordinated canary
  state or aggregated logs. Persist the volume to keep canaries valid across
  restarts of one instance.
- **Fake-key detection has limits.** Mirage spots the leaked key in request
  headers, the URL, and the first 64 KiB of uncompressed request bodies. It
  does not decompress uploads or look past 64 KiB, so a key sent gzipped or deep
  inside a large upload is missed.
