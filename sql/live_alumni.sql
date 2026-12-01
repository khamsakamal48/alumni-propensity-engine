-- Live Alumni: one current job per person (the table repeats each person once per education,
-- membership, award etc.). Run against database `live_alumni`.
-- Vendor scores (star rating, incredible prospect, AI predictions) are deliberately not selected.
select distinct on ("Person LiveAlumni ID")
       "Person LiveAlumni ID"                    as la_id,
       "Person Constituent ID"::text             as lookup_id,
       lower(trim("Person Email"))               as email,
       lower(trim("Contact Data Business Email")) as business_email,
       "Location Country"                        as la_country,
       "Location City"                           as la_city,
       coalesce("Company Record Standardized Name", "Employment Company Name") as company,
       "Employment Title"                        as title,
       "Employment Title Is Senior" = 'True'     as title_senior,
       "Employment Start Year"                   as job_start_y,
       "Employment Salary Min Converted"         as salary_min_usd,
       "Employment Salary Max Converted"         as salary_max_usd,
       "Company Details Size"                    as company_size,
       "Company Type Type"                       as company_type,
       "Company Industry Name"                   as industry
from data
order by "Person LiveAlumni ID";
