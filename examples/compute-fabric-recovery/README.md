# Compute Fabric reservation recovery replay

A fictional admission ledger holds a reservation across cancellation and a normal reopen. Matching termination evidence releases it so the next fictional job can queue.

Run on Linux with Node.js 24 from this directory.

```sh
node replay.mjs
node --test replay.test.mjs
```

The replay uses Node.js built-ins, a frozen clock, and a disposable owner-private directory. It prints JSON matching the [expected report](fixtures/expected-report.json). See the [methods](METHODS.md) for the exact sequence and [scenario fixture](fixtures/scenario.json) for the inputs.

The Blueprint's [MIT license](../../LICENSE) covers this example.
