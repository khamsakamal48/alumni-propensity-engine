-- Read-only recon query set 4. Run: psql -f recon/04.sql (connection from PG* env vars, see .env.example)
\pset pager off
create temp table alum as select distinct cc.constituent_id id from constituent_code_list cc where cc.description='Alumni';
create temp table g as select g.*, cl.description camp, case
 when cl.description ~* 'scholar|fellowship|award|prize|medal|student support|financial aid' then 'Scholarship/Student support'
 when cl.description ~* 'hostel|HATS|H\.A\.T\.S' then 'Hostel'
 when cl.description ~* 'legacy|class of|batch' then 'Batch legacy'
 when cl.description ~* 'chair|professor|faculty' then 'Chairs/Faculty'
 when cl.description ~* 'research|lab|centre|center|project' then 'Research/Centres'
 when cl.description ~* 'building|infra|bhavan|construct|renovat|auditorium|facility' then 'Infrastructure'
 when cl.description ~* 'department|dept|engineering|science' then 'Department'
 when cl.description ~* 'strategic|priority|unrestricted|general|heritage|corpus|endow' then 'Unrestricted/Endowment'
 when cl.description is null then '<no campaign>'
 else 'Other' end bucket
from gift_list g join alum a on a.id=g.constituent_id left join campaign_list cl on cl.id=g.gift_splits_0_campaign_id;
\echo '== alumni gifts by purpose bucket'
select bucket, count(*) gifts, count(distinct constituent_id) donors, round(sum(amount_value)::numeric/1e7,1) cr from g group by 1 order by 2 desc;
\echo '== top Other campaigns'
select camp, count(*) from g where bucket='Other' group by 1 order by 2 desc limit 20;
\echo '== gifts per alumni donor distribution'
select case when n=1 then '1' when n<=3 then '2-3' when n<=10 then '4-10' else '11+' end b, count(*) from (select constituent_id, count(*) n from g group by 1) x group by 1 order by 1;
\echo '== lifetime giving bands (alumni donors, INR)'
select case when s<1e4 then '<10k' when s<1e5 then '10k-1L' when s<1e6 then '1L-10L' when s<1e7 then '10L-1Cr' else '1Cr+' end b, count(*) from (select constituent_id, sum(amount_value) s from g where type in ('Donation','PledgePayment','GiftInKind') group by 1) x group by 1 order by 1;
\echo '== first gift: years after graduation (alumni donors)'
select width_bucket(fy - cy, 0, 50, 10) wb, min(fy-cy), max(fy-cy), count(*) from (select g.constituent_id, min(extract(year from g.date)) fy, min(s.class_of) cy from g join school_list s on s.constituent_id=g.constituent_id where s.class_of>1950 group by 1) x group by 1 order by 1;
\echo '== actions: email/meeting/event mentions'
select count(*) filter (where type ilike '%event%' or summary ilike '%event%') ev, count(*) filter (where category='Meeting') meet from action_list;
\echo '== date range of email_list adds (proxy for data freshness)'
select extract(year from date_modified)::int y, count(*) from constituent_list group by 1 order by 1;
