-- Read-only recon query set 2. Run: psql -f recon/02.sql (connection from PG* env vars, see .env.example)
\pset pager off
create temp view alum as select distinct constituent_id id from constituent_code_list where description='Alumni';
\echo '== alumni total / living / donors (any gift, hard credit)'
select count(*) alumni,
 count(*) filter (where not coalesce(c.deceased,false)) living,
 count(*) filter (where exists(select 1 from gift_list g where g.constituent_id=a.id)) donors,
 count(*) filter (where exists(select 1 from gift_list g where g.constituent_id=a.id and g.type='Donation')) donation_donors
from alum a join constituent_list c on c.id=a.id;
\echo '== campaign categories'
select campaign_category, count(*) from campaign_list group by 1 order by 2 desc limit 25;
\echo '== gifts by campaign category'
select coalesce(cl.campaign_category,'<none>') cat, count(*), count(distinct g.constituent_id) d from gift_list g left join campaign_list cl on cl.id=g.gift_splits_0_campaign_id group by 1 order by 2 desc limit 25;
\echo '== sample campaign descriptions'
select description from campaign_list order by random() limit 25;
\echo '== Gift Type / Affiliation / Source / CSR / Donor Type values'
select category, value, count(*) from gift_custom_fields where category in ('Gift Type','Affiliation','Source','Donor Type','Vertical Head') group by 1,2 order by 1,3 desc;
