-- Read-only recon query set 5. Run: psql -f recon/05.sql (connection from PG* env vars, see .env.example)
\pset pager off
create temp table alum as select distinct cc.constituent_id id, exists(select 1 from gift_list g where g.constituent_id=cc.constituent_id) donor from constituent_code_list cc join constituent_list c on c.id=cc.constituent_id where cc.description='Alumni' and not coalesce(c.deceased,false);
\echo '== donor rate life member vs not'
select lm, count(*), round(100.0*avg(donor::int),1) pct from (select a.*, exists(select 1 from constituent_code_list r where r.constituent_id=a.id and r.description='Life Member') lm from alum a) x group by 1;
\echo '== donor rate by phonathon touched'
select t, count(*), round(100.0*avg(donor::int),1) from (select a.*, exists(select 1 from action_list r where r.constituent_id=a.id) t from alum a) x group by 1;
\echo '== employer relationship freshness (date_modified year), alumni, current employer rows'
select extract(year from r.date_modified)::int y, count(distinct r.constituent_id) from relationship_list r join alum a on a.id=r.constituent_id where r.type='Employer' group by 1 order by 1;
\echo '== employer start_y known'
select count(distinct r.constituent_id) filter (where r.start_y is not null) has_start, count(distinct r.constituent_id) filter (where r.end_y is null) open_ended from relationship_list r join alum a on a.id=r.constituent_id where r.type='Employer';
\echo '== address/phone date_modified year (preferred address)'
select extract(year from ad.date_modified)::int y, count(*) from address_list ad join alum a on a.id=ad.constituent_id where ad.preferred group by 1 order by 1;
select extract(year from p.date_modified)::int y, count(*) from phone_list p join alum a on a.id=p.constituent_id where p.primary group by 1 order by 1;
\echo '== target2: lifetime >=1L, alumni'
select count(*) from (select constituent_id, sum(amount_value) s from gift_list g join alum a on a.id=g.constituent_id and a.donor where type in ('Donation','PledgePayment','GiftInKind') group by 1) x where s>=1e5;
\echo '== action date range / phonathon years'
select extract(year from date)::int y, count(*) from action_list group by 1 order by 1;
\echo '== country split'
select case when c.address_country ilike 'india' then 'India' else 'Abroad' end, count(*), round(100.0*avg(a.donor::int),1) from alum a join constituent_list c on c.id=a.id where c.address_country is not null group by 1;
