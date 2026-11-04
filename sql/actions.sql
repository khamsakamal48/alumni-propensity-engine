-- DRF actions (calls, meetings, emails). Used only when dated before the snapshot,
-- so they can never follow a gift they would "predict".
select a.constituent_id, a.date::date as action_date, a.category, a.type
from action_list a
where a.date is not null;
