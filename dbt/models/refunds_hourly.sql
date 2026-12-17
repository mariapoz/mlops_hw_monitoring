{{ config(materialized='table') }}
select date_trunc('hour', created_at) as hour_utc,
       source, version,
       count(*) as requests,
       count(*) filter (where review) as flagged,
       coalesce(sum(amount) filter (where review), 0) as review_rub,
       count(*) filter (where review and label is not null) as checked,
       count(*) filter (where review and label = 1) as hits,
       now() as refreshed_at
from public.decisions
group by 1, 2, 3
