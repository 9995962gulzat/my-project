-- Таблица сохранённых сделок калькулятора.
-- Применено вручную в SQL Editor 15.11.2026; файл сохранён как миграция, чтобы схема была в репозитории.

create table if not exists public.deals (
  id          uuid primary key default gen_random_uuid(),
  user_id     uuid not null default auth.uid() references auth.users(id) on delete cascade,
  title       text not null,
  currency    text not null default 'USD' check (currency in ('USD','EUR','RUB')),
  inputs      jsonb not null,
  revenue     numeric,
  net_profit  numeric,
  roi         numeric,
  fx_rate     numeric,
  created_at  timestamptz not null default now()
);

create index if not exists deals_user_id_idx on public.deals (user_id);

alter table public.deals enable row level security;

-- Каждый пользователь видит и меняет только свои сделки (проверка на сервере)
create policy "Свои сделки: чтение"    on public.deals for select using (auth.uid() = user_id);
create policy "Свои сделки: создание"  on public.deals for insert with check (auth.uid() = user_id);
create policy "Свои сделки: изменение" on public.deals for update using (auth.uid() = user_id);
create policy "Свои сделки: удаление"  on public.deals for delete using (auth.uid() = user_id);
