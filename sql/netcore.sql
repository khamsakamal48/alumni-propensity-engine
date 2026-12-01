-- Netcore email activity per address in a window [start, end). Run against database `netcore`.
-- Mail-merge fields (pledged_amount, received_amount, balance_amount, ask_sentence) hold gift data
-- and are never selected. Opens are counted but treated as unreliable (image pre-loading).
select lower(trim("EMAIL (Primary Key)"))                                  as email,
       count(*)                                                            as n_sent,
       count(*) filter (where status in ('Opened', 'Clicked'))            as n_opened,
       count(*) filter (where status = 'Clicked')                          as n_clicked,
       count(*) filter (where coalesce("Bounce Type", '') = 'Hard Bounce') as n_hard_bounce,
       count(*) filter (where coalesce("Unsub reason", '') <> '')          as n_unsub
from detailed_report
where "Sent Date" >= %(start)s and "Sent Date" < %(end)s
group by 1;
