# OUTLANDS architecture

[Blueprint home](../README.md) · [Staged setup](26-workspace-setup.md) · [Blueprint reference](BLUEPRINT-REFERENCE.md) · [Branding](04-branding.md)

Each diagram describes a Blueprint example using fictional data. The landing-page
diagram shows the workspace roles. The diagrams below show the requests that
move between services and the evidence used to decide whether to proceed.

## Local Workbench request flow

~~~mermaid
%%{init: {"theme":"base","sequence":{"actorMargin":28,"width":108,"diagramMarginX":16},"themeVariables":{"background":"#09090B","primaryColor":"#141418","primaryTextColor":"#F4F4F5","primaryBorderColor":"#F43F5E","lineColor":"#F43F5E","secondaryColor":"#1E1E24","secondaryTextColor":"#F4F4F5","tertiaryColor":"#09090B","signalColor":"#B6B6C2","signalTextColor":"#F4F4F5","noteBkgColor":"#1E1E24","noteBorderColor":"#FBBF24","noteTextColor":"#F4F4F5","activationBkgColor":"#1E1E24","labelBoxBkgColor":"#141418","labelBoxBorderColor":"#F43F5E","labelTextColor":"#F4F4F5","loopTextColor":"#F4F4F5","fontFamily":"system-ui, sans-serif"}}}%%
sequenceDiagram
    accTitle: Seeded Open WebUI request flow
    accDescr: The gateway checks a fictional source and uses local Ollama only for a verified match. ClickHouse stores the outcome and count.
    participant B as Browser
    participant P as Loopback relay
    participant W as Open WebUI
    participant G as Fixture gateway
    participant R as Retrieval
    participant O as Ollama
    participant C as ClickHouse
    B->>P: Submit fictional question
    P->>W: Forward authenticated chat
    W->>G: Open a completion stream
    G->>R: Check the seeded source
    alt Source matches
        R-->>G: Passage and citation
        G->>O: Generate locally from the passage
        O-->>G: Neri
    else Source absent or fails integrity
        R-->>G: No match or integrity error
        Note over G,O: Skip local generation
    end
    G->>C: Store outcome and count
    G-->>W: Stream answer or error
    W-->>P: Render chat and citation when matched
    P-->>B: Return app response
~~~

The [seeded Workbench](../examples/workbench-local-stack/README.md) publishes only
the relay on loopback and puts the app services on an internal Compose network.
The gateway receives the result first, then writes the outcome and count.
Grafana reads those fields through its read-only ClickHouse account. Open WebUI
keeps its native sign-in.

## Stateful recovery evidence

~~~mermaid
%%{init: {"theme":"base","themeVariables":{"background":"#09090B","primaryColor":"#141418","primaryTextColor":"#F4F4F5","primaryBorderColor":"#F43F5E","lineColor":"#F43F5E","edgeLabelBackground":"#1E1E24","fontFamily":"system-ui, sans-serif"}}}%%
flowchart TD
    accTitle: Backup restore decisions
    accDescr: Missing evidence holds the restore. A mismatch blocks it. Verified evidence permits a disposable restore through checkpoint 45.
    Copy["Surviving backup copy"] --> Review{"Independent manifest available?"}
    Review -->|No| Hold["Hold for evidence"]
    Review -->|Yes| Match{"Bytes and workload lineage match?"}
    Match -->|No| Block["Block restore"]
    Match -->|Yes| Restore["Restore four rows in disposable SQLite"]
    Restore --> Verify["Read checkpoint 45 and remove scratch state"]
    classDef caution fill:#1E1E24,stroke:#FBBF24,color:#F4F4F5
    class Hold,Block caution
~~~

The [control-plane-independent restore drill](../examples/k3s-control-plane-independent-backup-restore-drill/README.md)
checks a surviving copy against an independent manifest and the intended workload
lineage. The approved case rebuilds and reads back a disposable database. The
[K3s learning path](START-HERE.md#rehearse-k3s-stateful-recovery) connects that
exercise to checkpoint selection, failback, and scheduled backup verification.
