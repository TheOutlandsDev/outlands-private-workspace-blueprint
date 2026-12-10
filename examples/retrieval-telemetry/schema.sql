CREATE TABLE telemetry.retrieval_outcomes
(
    outcome Enum8('error' = 1, 'matched' = 2, 'no_match' = 3),
    runs UInt32,
    CONSTRAINT positive_runs CHECK runs > 0
)
ENGINE = MergeTree
ORDER BY outcome;
