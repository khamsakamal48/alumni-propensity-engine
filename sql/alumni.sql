-- Living alumni: constituent code 'Alumni', not deceased (CLAUDE.md definition).
-- Static RE attributes only. Address is the current preferred address (undated; see leakage checks).
select c.id as constituent_id,
       c.lookup_id,
       c.gender,
       c.birthdate_y,
       c.address_country,
       c.address_city,
       c.address_state,
       exists (select 1 from constituent_code_list x
               where x.constituent_id = c.id and x.description = 'Life Member') as life_member
from constituent_list c
where not coalesce(c.deceased, false)
  and exists (select 1 from constituent_code_list cc
              where cc.constituent_id = c.id and cc.description = 'Alumni');
