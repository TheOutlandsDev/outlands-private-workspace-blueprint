# Project coverage replay methods

The [metric fixture](fixtures/project-metrics.json) contains normalized observations modeled on Git Manager's project coverage logic. Git and source rows supply facts for a named fictitious project. A delivery row contains one boolean per observed check, and the report counts the checks that are reporting. The program groups by project name and prints rows in alphabetical order.

| Project | Git evidence | Source evidence | Reporting delivery checks |
| --- | --- | --- | --- |
| Cedar | Initialized and clean | Successful scan, 12 files | 1 |
| Juniper | Initialized and dirty | Successful scan, 0 files | Unrecorded |
| Willow | Initialized, cleanliness unrecorded | Scan and file count unrecorded | Unrecorded |

JSON `null` represents an unrecorded value. A failed scan returns `false` for scan success and `null` for the file count. A recorded delivery row may also yield a measured zero. The [expected report](fixtures/expected-report.json) freezes the exact output. The tests check that report, the zero and missing cases, failed scans, and duplicate project observations.

The replay runs offline from the checked-in fixture. The live collectors, repository checkouts, remotes, dashboard addresses, and real metrics stay in the private environment.
