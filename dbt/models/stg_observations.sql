select
    o.batch_id::text || ':' || o.job_id as observation_key,
    b.provider,
    b.board,
    b.interval_start,
    b.attempt_id,
    b.rule_version,
    o.*
from {{ source('evidence', 'observations') }} o
join {{ source('evidence', 'batches') }} b using (batch_id)
