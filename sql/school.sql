-- IIT Bombay education records (one row per degree).
select s.constituent_id,
       nullif(regexp_replace(s.class_of, '\D', '', 'g'), '')::int as class_of,
       s.degree,
       s.majors_0 as department,
       s.social_organization as hostel_raw,
       s."primary" as is_primary
from school_list s
where s.school ilike '%Bombay%';
