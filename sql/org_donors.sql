-- Organisations that have given to IITB (for the "employer is an IITB donor" connection tie).
select c.id as org_id, lower(trim(c.name)) as org_name
from constituent_list c
where c.type = 'Organization'
  and exists (select 1 from gift_list g where g.constituent_id = c.id
              and g.type in ('Donation', 'PledgePayment', 'GiftInKind', 'Other'));
