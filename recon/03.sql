-- Read-only recon query set 3. Run: psql -f recon/03.sql (connection from PG* env vars, see .env.example)
\pset pager off
create temp table alum as select distinct cc.constituent_id id, exists(select 1 from gift_list g where g.constituent_id=cc.constituent_id) donor from constituent_code_list cc join constituent_list c on c.id=cc.constituent_id where cc.description='Alumni' and not coalesce(c.deceased,false);
\echo '== coverage among living alumni (all / donors / non-donors)'
select 'n' f, count(*) a, count(*) filter(where donor) d, count(*) filter(where not donor) nd from alum
union all select 'birth year', count(*), count(*) filter(where donor), count(*) filter(where not donor) from alum a join constituent_list c on c.id=a.id where c.birthdate_y is not null
union all select 'gender known', count(*), count(*) filter(where donor), count(*) filter(where not donor) from alum a join constituent_list c on c.id=a.id where c.gender in ('Male','Female')
union all select 'marital', count(*), count(*) filter(where donor), count(*) filter(where not donor) from alum a join constituent_list c on c.id=a.id where c.marital_status is not null
union all select 'pref address country', count(*), count(*) filter(where donor), count(*) filter(where not donor) from alum a join constituent_list c on c.id=a.id where c.address_country is not null
union all select 'pref city', count(*), count(*) filter(where donor), count(*) filter(where not donor) from alum a join constituent_list c on c.id=a.id where c.address_city is not null
union all select 'active email', count(*), count(*) filter(where donor), count(*) filter(where not donor) from alum a where exists(select 1 from email_list e where e.constituent_id=a.id and not coalesce(e.inactive,false) and not coalesce(e.do_not_email,false))
union all select 'phone', count(*), count(*) filter(where donor), count(*) filter(where not donor) from alum a where exists(select 1 from phone_list e where e.constituent_id=a.id and not coalesce(e.inactive,false))
union all select 'linkedin', count(*), count(*) filter(where donor), count(*) filter(where not donor) from alum a where exists(select 1 from online_presence_list e where e.constituent_id=a.id and e.address ilike '%linkedin%')
union all select 'school rec', count(*), count(*) filter(where donor), count(*) filter(where not donor) from alum a where exists(select 1 from school_list s where s.constituent_id=a.id)
union all select 'class_of', count(*), count(*) filter(where donor), count(*) filter(where not donor) from alum a where exists(select 1 from school_list s where s.constituent_id=a.id and s.class_of is not null)
union all select 'degree', count(*), count(*) filter(where donor), count(*) filter(where not donor) from alum a where exists(select 1 from school_list s where s.constituent_id=a.id and s.degree is not null)
union all select 'major/dept', count(*), count(*) filter(where donor), count(*) filter(where not donor) from alum a where exists(select 1 from school_list s where s.constituent_id=a.id and s.majors_0 is not null)
union all select 'hostel(social_org)', count(*), count(*) filter(where donor), count(*) filter(where not donor) from alum a where exists(select 1 from school_list s where s.constituent_id=a.id and s.social_organization is not null)
union all select 'employer rel', count(*), count(*) filter(where donor), count(*) filter(where not donor) from alum a where exists(select 1 from relationship_list r where r.constituent_id=a.id and r.type ilike any(array['%employ%']))
union all select 'any position', count(*), count(*) filter(where donor), count(*) filter(where not donor) from alum a where exists(select 1 from relationship_list r where r.constituent_id=a.id and r.position is not null)
union all select 'spouse', count(*), count(*) filter(where donor), count(*) filter(where not donor) from alum a where exists(select 1 from relationship_list r where r.constituent_id=a.id and r.is_spouse)
union all select 'any action', count(*), count(*) filter(where donor), count(*) filter(where not donor) from alum a where exists(select 1 from action_list r where r.constituent_id=a.id)
union all select 'any note', count(*), count(*) filter(where donor), count(*) filter(where not donor) from alum a where exists(select 1 from notes r where r.constituent_id=a.id)
union all select 'opportunity', count(*), count(*) filter(where donor), count(*) filter(where not donor) from alum a where exists(select 1 from opportunity_list r where r.constituent_id=a.id)
union all select 'Life Member', count(*), count(*) filter(where donor), count(*) filter(where not donor) from alum a where exists(select 1 from constituent_code_list r where r.constituent_id=a.id and r.description='Life Member')
union all select 'Live Alumni code', count(*), count(*) filter(where donor), count(*) filter(where not donor) from alum a where exists(select 1 from constituent_code_list r where r.constituent_id=a.id and r.description='Live Alumni - Alums')
union all select 'assigned fundraiser', count(*), count(*) filter(where donor), count(*) filter(where not donor) from alum a join constituent_list c on c.id=a.id where c.constituent_assigned_fundraisers_0_id is not null
union all select 'soft credit recv', count(*), count(*) filter(where donor), count(*) filter(where not donor) from alum a where exists(select 1 from gift_list g where g.soft_credits_0_constituent_id=a.id);
\echo '== relationship types top'
select type, reciprocal_type, count(*) from relationship_list group by 1,2 order by 3 desc limit 15;
\echo '== action types'
select category, type, count(*) from action_list group by 1,2 order by 3 desc limit 20;
\echo '== school social_org sample / degree top'
select social_organization, count(*) from school_list group by 1 order by 2 desc limit 8;
select degree, count(*) from school_list group by 1 order by 2 desc limit 10;
\echo '== notes types'
select type, count(*) from notes group by 1 order by 2 desc limit 10;
\echo '== opportunity purpose/status'
select purpose, count(*) from opportunity_list group by 1 order by 2 desc limit 10;
select status, count(*) from opportunity_list group by 1 order by 2 desc limit 10;
\echo '== online presence types'
select type, count(*) from online_presence_list group by 1 order by 2 desc limit 8;
