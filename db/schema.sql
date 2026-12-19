-- Kirana Insights: serving schema for Supabase / Postgres (synthetic dataset A, 400 stores).
-- Loaded by db/load_supabase.py. Safe to re-run: tables are created only if missing.
-- Row level security is ON for every table. Serving tables allow public read-only access
-- (anon + authenticated) so a hosted app can read them with the anon key; nothing is writable
-- from the API. planted_events (the evaluation answer key) has no public policy.

create table if not exists stores (
  store_id      text primary key,
  name          text not null,
  area          text,
  city          text,
  locality      text,
  size_band     text check (size_band in ('small', 'medium', 'large')),
  onboarded_on  date,
  is_holdout    boolean not null default false,
  dataset_id    text not null,
  as_of         date,
  data_through  date,
  featured_label text
);

create table if not exists store_kpis (
  store_id              text primary key references stores on delete cascade,
  sales_7d_inr          numeric,
  sales_prev_7d_inr     numeric,
  change_pct            numeric,
  txn_7d                integer,
  avg_ticket_inr        numeric,
  unique_customers_7d   integer,
  repeat_rate_pct       numeric
);

create table if not exists store_hourly (
  store_id   text references stores on delete cascade,
  hour       smallint check (hour between 0 and 23),
  share_pct  numeric,
  is_rush    boolean not null default false,
  primary key (store_id, hour)
);

create table if not exists store_daily (
  store_id      text references stores on delete cascade,
  day           date,
  sales_inr     numeric,
  baseline_inr  numeric,
  primary key (store_id, day)
);

create table if not exists store_peer (
  store_id    text primary key references stores on delete cascade,
  percentile  integer check (percentile between 0 and 100),
  group_size  integer,
  tier_label  text,
  movement    text
);

create table if not exists store_outlook (
  store_id  text primary key references stores on delete cascade,
  low_inr   numeric,
  mid_inr   numeric,
  high_inr  numeric,
  label     text
);

create table if not exists insights (
  insight_id        text primary key,
  store_id          text not null references stores on delete cascade,
  rank              smallint not null,
  trigger_id        text,
  family            text,
  tone              text,
  impact_inr_month  numeric,
  impact_label      text,
  action_title      text,
  why_action_works  text,
  saw_title         text,
  saw_evidence      text,
  samjhiye          text,
  key_numbers       jsonb
);
create index if not exists insights_store_idx on insights (store_id, rank);

create table if not exists planted_events (
  id           bigserial primary key,
  store_id     text not null references stores on delete cascade,
  is_holdout   boolean,
  event_type   text,
  trigger_id   text,
  should_fire  boolean,
  start_date   date,
  end_date     date,
  params       jsonb
);
create index if not exists planted_events_store_idx on planted_events (store_id);

-- Row level security
alter table stores          enable row level security;
alter table store_kpis      enable row level security;
alter table store_hourly    enable row level security;
alter table store_daily     enable row level security;
alter table store_peer      enable row level security;
alter table store_outlook   enable row level security;
alter table insights        enable row level security;
alter table planted_events  enable row level security;

do $$
declare t text;
begin
  foreach t in array array['stores','store_kpis','store_hourly','store_daily','store_peer','store_outlook','insights'] loop
    execute format('drop policy if exists "public read" on %I', t);
    execute format('create policy "public read" on %I for select to anon, authenticated using (true)', t);
  end loop;
end $$;
