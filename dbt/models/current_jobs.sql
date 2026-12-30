select
    s.provider || ':' || s.board || ':' || s.job_id as job_key,
    s.*,
    a.synthetic,
    a.health as collection_health,
    a.manifest_path,
    a.manifest_hash,
    a.observed_at as decision_observed_at,
    b.interval_start as last_valid_interval,
    b.attempt_id as last_valid_attempt,
    valid_attempt.manifest_path as last_valid_manifest_path,
    o.raw_hash,
    o.record_hash,
    o.page_index,
    o.record_index
from {{ source('evidence', 'job_state') }} s
join {{ source('evidence', 'attempts') }} a on a.attempt_id = s.evidence_attempt
join {{ source('evidence', 'batches') }} b on b.batch_id = s.last_valid_batch
join {{ source('evidence', 'attempts') }} valid_attempt
  on valid_attempt.attempt_id = b.attempt_id
join {{ ref('stg_observations') }} o
  on o.batch_id = s.last_valid_batch and o.job_id = s.job_id
