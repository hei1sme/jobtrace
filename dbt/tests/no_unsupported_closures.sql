-- These list APIs cannot prove closure. Any closed output is an actionable bug.
select * from {{ ref('current_jobs') }}
where provider in ('greenhouse', 'lever') and status = 'closed'
