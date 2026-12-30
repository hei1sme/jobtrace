select o.* from {{ ref('stg_observations') }} o
join {{ source('evidence', 'attempts') }} a on o.attempt_id = a.attempt_id
where a.health != 'complete' or a.quarantined != 0
