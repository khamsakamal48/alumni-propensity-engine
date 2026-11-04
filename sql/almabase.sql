-- Almabase portal profile. "Constituent Id" is the RE lookup_id stored as text like '103035.0'.
-- Casts go through ::text so the query works whether a column was loaded as text or as a number.
-- Gift totals in Almabase are reconciliation-only and are deliberately not selected.
select split_part(a."Constituent Id"::text, '.', 1)          as lookup_id,
       a."Is Registered"                                 as is_registered,
       nullif(a."Registration Date"::text, '')::timestamp::date            as registration_date,
       nullif(a."Last Login Date"::text, '')::timestamp::date             as last_login_date,
       nullif(a."Profile Completion Score"::text, '')::numeric as profile_completion,
       nullif(a."Number of Events Registered"::text, '')::int as n_events,
       array_remove(array[a."Event Name (1)", a."Event Name (2)", a."Event Name (3)", a."Event Name (4)",
             a."Event Name (5)", a."Event Name (6)", a."Event Name (7)", a."Event Name (8)",
             a."Event Name (9)", a."Event Name (10)", a."Event Name (11)", a."Event Name (12)",
             a."Event Name (13)", a."Event Name (14)", a."Event Name (15)"], null) as events,
       a."Chapter"                                       as chapter,
       a."Is Mentor"                                     as is_mentor,
       a."Employer (1)" as employer_1, a."Job Title (1)" as title_1, a."Start Year (1)" as start_1, a."End Year (1)" as end_1,
       a."Employer (2)" as employer_2, a."Job Title (2)" as title_2, a."Start Year (2)" as start_2, a."End Year (2)" as end_2,
       a."Employer (3)" as employer_3, a."Job Title (3)" as title_3, a."Start Year (3)" as start_3, a."End Year (3)" as end_3,
       a."Employer (4)" as employer_4, a."Job Title (4)" as title_4, a."Start Year (4)" as start_4, a."End Year (4)" as end_4,
       a."Employer (5)" as employer_5, a."Job Title (5)" as title_5, a."Start Year (5)" as start_5, a."End Year (5)" as end_5
from almabase_raw a
where a."Constituent Id" is not null;
