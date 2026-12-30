select * from {{ ref('current_jobs') }}
where status = 'closed' and (provider != 'jobicy' or reason != 'jobicy_explicit_closed')
