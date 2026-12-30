select * from {{ ref('current_jobs') }}
where status = 'uncertain'
  and (last_valid_status not in ('open','closed') or last_valid_batch is null
       or last_seen_at is null or reason not in ('collection_incomplete','absent_from_complete_feed'))
