-- reel_maker demo schema (Supabase / Postgres). Run in the Supabase SQL editor.
-- Shapes of JSON columns are in docs/contracts.md.

create extension if not exists "pgcrypto";

create table if not exists shops (
  id uuid primary key default gen_random_uuid(),
  name text not null,
  owner_name text,
  phone text,
  area text default 'Paschim Vihar',
  region text default 'west-delhi',
  category text,                       -- boutique, jeweller, sweets, cafe, salon
  language text default 'hinglish',
  brand jsonb default '{}'::jsonb,     -- {logo_asset_id, colors: [], font}
  memory jsonb,                        -- shop memory from Gemini
  monthly_cost_limit_inr integer default 300,
  created_at timestamptz default now()
);

create table if not exists assets (
  id uuid primary key default gen_random_uuid(),
  shop_id uuid references shops(id) on delete cascade,
  kind text not null check (kind in (
    'photo','video','voice_note','logo','music',
    'cutout','background','ai_still','ai_clip','voice',
    'scene_render','reel_render','post_render','summary_audio')),
  storage_key text not null,           -- shops/{shop_id}/uploads|generated/{id}.{ext}
  mime text,
  width integer,
  height integer,
  duration_s numeric,
  meta jsonb default '{}'::jsonb,
  created_at timestamptz default now()
);

create table if not exists voice_notes (
  id uuid primary key default gen_random_uuid(),
  shop_id uuid references shops(id) on delete cascade,
  audio_asset_id uuid references assets(id),
  transcript text,
  summary text,
  summary_audio_asset_id uuid references assets(id),
  confirmed boolean default false,
  created_at timestamptz default now()
);

create table if not exists ideas (
  id uuid primary key default gen_random_uuid(),
  shop_id uuid references shops(id) on delete cascade,
  week_start date not null,
  kind text not null check (kind in ('post','reel')),
  title text not null,
  brief text,
  festival_id text,
  template_id text,
  offer_suggestion text,               -- only a suggestion; owner must confirm
  payload jsonb default '{}'::jsonb,   -- reel ideas: draft scenes
  status text default 'suggested' check (status in ('suggested','approved','rejected','done')),
  created_at timestamptz default now()
);

create table if not exists posts (
  id uuid primary key default gen_random_uuid(),
  shop_id uuid references shops(id) on delete cascade,
  idea_id uuid references ideas(id),
  product_asset_id uuid references assets(id),
  cutout_asset_id uuid references assets(id),
  background_asset_id uuid references assets(id),
  final_asset_id uuid references assets(id),
  text jsonb default '{}'::jsonb,      -- {headline, price, offer, owner_confirmed_offer: bool}
  background_prompt text,
  caption text,
  hashtags text[],
  redos_used integer default 0,
  status text default 'draft' check (status in ('draft','generating','ready','failed','posted')),
  posted_at timestamptz,
  created_at timestamptz default now()
);

create table if not exists reels (
  id uuid primary key default gen_random_uuid(),
  shop_id uuid references shops(id) on delete cascade,
  idea_id uuid references ideas(id),
  title text,
  spec jsonb not null default '{}'::jsonb,   -- reel spec with scenes (docs/contracts.md)
  version integer default 1,
  final_asset_id uuid references assets(id),
  redos_used integer default 0,
  status text default 'draft' check (status in ('draft','planning','rendering','ready','failed','posted')),
  posted_at timestamptz,
  created_at timestamptz default now(),
  updated_at timestamptz default now()
);

create table if not exists reel_versions (
  id uuid primary key default gen_random_uuid(),
  reel_id uuid references reels(id) on delete cascade,
  version integer not null,
  spec jsonb not null,
  created_at timestamptz default now()
);

create table if not exists jobs (
  id uuid primary key default gen_random_uuid(),
  shop_id uuid references shops(id) on delete cascade,
  type text not null check (type in (
    'shop_memory','ideas_generate','post_generate','reel_plan',
    'scene_ai_still','scene_render','reel_render')),
  payload jsonb not null default '{}'::jsonb,
  status text default 'queued' check (status in ('queued','running','done','failed')),
  result jsonb,
  error text,
  attempts integer default 0,
  created_at timestamptz default now(),
  started_at timestamptz,
  finished_at timestamptz
);
create index if not exists jobs_queue_idx on jobs (status, created_at);

create table if not exists costs (
  id uuid primary key default gen_random_uuid(),
  shop_id uuid references shops(id) on delete cascade,
  job_id uuid references jobs(id),
  provider text not null,              -- google, fal, sarvam
  model text not null,
  units numeric,                       -- images, seconds, characters, minutes
  cost_inr numeric(10,2) not null,
  created_at timestamptz default now()
);
create index if not exists costs_shop_month_idx on costs (shop_id, created_at);

-- Demo note: no login yet. Use the service role key only on servers (Next.js server routes, worker).
-- Turn on row level security before any real shop logs in.
