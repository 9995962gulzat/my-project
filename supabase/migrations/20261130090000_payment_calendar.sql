-- Платёжный календарь: поля сделки для календаря и настройки календаря аккаунта.
-- Спецификация: docs/spec-key-feature.md, раздел 5.1. План: docs/plan-key-feature.md, шаг 1.3.
-- Старые сделки получают значения по умолчанию; существующие данные не меняются.

begin;

-- 1. Новые поля сделки
alter table public.deals
  add column if not exists supply_date        date,
  add column if not exists destination        text,
  add column if not exists buyer_terms        text not null default 'after_receipt',
  add column if not exists prepay_pct         numeric,
  add column if not exists payment_delay_days integer not null default 0,
  add column if not exists confirmed_at       timestamptz;

alter table public.deals
  add constraint deals_destination_check        check (destination in ('eu','tr','cn')),
  add constraint deals_buyer_terms_check        check (buyer_terms in ('prepay_scans','after_receipt')),
  add constraint deals_prepay_pct_check         check (prepay_pct between 1 and 99),
  add constraint deals_payment_delay_days_check check (payment_delay_days >= 0);

comment on column public.deals.supply_date        is 'Дата поставки и оплаты поставщику';
comment on column public.deals.destination        is 'Направление: eu — Европа, tr — Турция, cn — Китай; задаёт срок доставки';
comment on column public.deals.buyer_terms        is 'Условия оплаты покупателя: prepay_scans — предоплата + остаток по сканам, after_receipt — 100% через 7 дней после получения';
comment on column public.deals.prepay_pct         is 'Процент предоплаты (только для prepay_scans)';
comment on column public.deals.payment_delay_days is 'Задержка оплаты покупателя, дней';
comment on column public.deals.confirmed_at       is 'Когда сделку подтвердил финансист; null — сделка только сохранена';

-- 2. Настройки календаря: одна строка на аккаунт
create table if not exists public.calendar_settings (
  user_id         uuid primary key default auth.uid() references auth.users(id) on delete cascade,
  opening_balance numeric,
  balance_date    date,
  credit_limit    numeric check (credit_limit >= 0),
  updated_at      timestamptz not null default now()
);

comment on table public.calendar_settings is 'Остаток на начало и лимит кредитной линии для платёжного календаря';

alter table public.calendar_settings enable row level security;

-- Каждый пользователь видит и меняет только свои настройки (проверка на сервере)
create policy "Свои настройки календаря: чтение"   on public.calendar_settings for select using (auth.uid() = user_id);
create policy "Свои настройки календаря: создание" on public.calendar_settings for insert with check (auth.uid() = user_id);
create policy "Свои настройки календаря: изменение" on public.calendar_settings for update using (auth.uid() = user_id) with check (auth.uid() = user_id);

commit;
