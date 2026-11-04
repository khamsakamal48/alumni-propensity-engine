-- Every email address ever held by a constituent (active or not), for matching Netcore and Live Alumni.
select e.constituent_id, lower(trim(e.address)) as email
from email_list e
where e.address like '%@%';
