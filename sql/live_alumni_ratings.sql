-- Live Alumni's own vendor scores. Used ONLY to compare against our ranking (section 6),
-- never as model inputs (plan item 05). Run against database `live_alumni`.
select distinct on ("Person LiveAlumni ID")
       "Person LiveAlumni ID"                 as la_id,
       "Person Rating (stars)"                as la_stars,
       "Person Is Incredible Prospect"        as la_incredible,
       "AI Predictions Donation Probability"  as la_ai_probability
from data
order by "Person LiveAlumni ID";
