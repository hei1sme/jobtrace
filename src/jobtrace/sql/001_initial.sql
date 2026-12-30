create schema if not exists jobtrace;
create table if not exists jobtrace.attempts (
    attempt_id uuid primary key,
    provider text not null,
    board text not null,
    interval_start timestamptz not null,
    observed_at timestamptz not null,
    finished_at timestamptz not null,
    health text not null check (health in ('pending','complete','incomplete','conflict','load_failed')),
    reason text not null,
    manifest_path text not null,
    manifest_hash text not null check (length(manifest_hash)=64),
    snapshot_hash text not null check (length(snapshot_hash)=64),
    rule_version text not null,
    request_count integer not null check (request_count >= 0),
    observed integer not null,
    accepted integer not null,
    quarantined integer not null,
    duration_seconds double precision not null,
    synthetic boolean not null
);
create index if not exists attempts_source_interval_idx
    on jobtrace.attempts(provider,board,interval_start);
create table if not exists jobtrace.batches (
    batch_id bigint generated always as identity primary key,
    provider text not null,
    board text not null,
    interval_start timestamptz not null,
    rule_version text not null,
    snapshot_hash text not null,
    attempt_id uuid not null references jobtrace.attempts,
    unique(provider,board,interval_start,rule_version)
);
create index if not exists batches_attempt_idx on jobtrace.batches(attempt_id);
create table if not exists jobtrace.observations (
    batch_id bigint not null references jobtrace.batches,
    job_id text not null,
    title text not null,
    source_url text not null,
    source_time timestamptz,
    location text,
    record_hash text not null,
    raw_hash text not null,
    page_index integer not null,
    record_index integer not null,
    status text not null check(status in ('open','closed')),
    reason text not null,
    primary key(batch_id,job_id)
);
create table if not exists jobtrace.quarantine (
    attempt_id uuid not null references jobtrace.attempts,
    page_index integer not null,
    record_index integer not null,
    reason text not null,
    raw_hash text not null,
    primary key(attempt_id,page_index,record_index)
);
-- Source-scoped IDs deliberately avoid speculative company/name matching.
-- State is a rebuildable projection, not the evidence of record.
create table if not exists jobtrace.job_state (
    provider text not null,
    board text not null,
    job_id text not null,
    title text not null,
    source_url text not null,
    status text not null check(status in ('open','closed','uncertain')),
    last_valid_status text not null check(last_valid_status in ('open','closed')),
    last_seen_at timestamptz not null,
    source_time timestamptz,
    evaluated_interval timestamptz not null,
    reason text not null,
    evidence_attempt uuid not null references jobtrace.attempts,
    last_valid_batch bigint not null references jobtrace.batches,
    primary key(provider,board,job_id)
);
create index if not exists state_evidence_idx on jobtrace.job_state(evidence_attempt);
create index if not exists state_batch_idx on jobtrace.job_state(last_valid_batch);
