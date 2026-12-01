-- Batch leaders and employers. Employer history feeds capacity only (decision Oct 13).
select r.constituent_id, r.type, r.relation_id, r.name, r.position, r.start_y, r.end_y
from relationship_list r
where r.type = 'Batch Leader'
   or (r.type = 'Employer' and coalesce(r.reciprocal_type, 'Employee') = 'Employee');
