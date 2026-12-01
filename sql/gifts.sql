-- Gifts that count as giving (Nov 4 decision): Donation, PledgePayment, GiftInKind, Other.
-- RE pledge rows (Pledge, MatchingGiftPledge) are ignored as inaccurate.
select g.constituent_id,
       g.date::date   as gift_date,
       g.amount_value as amount,
       g.type,
       cl.description as campaign
from gift_list g
left join campaign_list cl on cl.id = g.gift_splits_0_campaign_id
where g.type in ('Donation', 'PledgePayment', 'GiftInKind', 'Other')
  and g.date is not null;
