-- Read-only recon query set 1. Run: psql -f recon/01.sql (connection from PG* env vars, see .env.example)
\echo '== constituent types'
select type, count(*) from constituent_list group by 1 order by 2 desc;
\echo '== constituent codes'
select description, count(distinct constituent_id) from constituent_code_list group by 1 order by 2 desc limit 30;
\echo '== funds'
select id, description, lookup_id from fund_list;
\echo '== gift types/status'
select type, subtype, count(*), round(sum(amount_value)::numeric/1e7,2) cr from gift_list group by 1,2 order by 3 desc;
\echo '== gift by fund'
select f.description, count(*), count(distinct g.constituent_id) donors, round(sum(g.amount_value)::numeric/1e7,2) cr from gift_list g left join fund_list f on f.id=g.gift_splits_0_fund_id group by 1 order by 2 desc;
\echo '== gift custom field categories'
select category, count(*), count(distinct value) from gift_custom_fields group by 1 order by 2 desc limit 30;
\echo '== gift years'
select extract(year from date)::int y, count(*), count(distinct constituent_id) from gift_list group by 1 order by 1;
