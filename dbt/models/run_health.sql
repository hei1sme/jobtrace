select
    provider,
    board,
    interval_start,
    synthetic,
    count(*) as attempts,
    bool_or(health = 'complete') as succeeded,
    count(*) filter (where health = 'load_failed') as publication_failures,
    count(*) filter (where health = 'incomplete') as incomplete_attempts,
    count(*) filter (where health = 'pending') as pending_attempts,
    sum(request_count) as requests,
    sum(quarantined) as quarantine_items,
    max(observed_at) filter (where health = 'complete') as last_successful_observation,
    max(finished_at) as last_attempt_finished,
    sum(duration_seconds) as processing_seconds
from {{ source('evidence', 'attempts') }}
group by provider, board, interval_start, synthetic
