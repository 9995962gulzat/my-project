-- Правила «только один раз» в базе, а не только на странице.
-- Таблица правил: docs/once-rules.md (правила 3 и 4). Спецификация: docs/spec-key-feature.md, 5.1, ФТ-10.
--  * fx_rate — курс на день первого сохранения: меняется, только если курса не было или сменилась валюта.
--  * confirmed_at — подтверждение один раз: поставить (null → время) и снять (время → null) можно,
--    заменить одно время подтверждения другим — нельзя.
-- Правила действуют для запросов сайта и API (роли authenticated, anon). Панель Supabase (postgres)
-- и service_role не ограничены — чтобы можно было исправить данные вручную.
-- Существующие строки не меняются: триггер срабатывает только на будущие update.

begin;

create or replace function public.deals_once_rules()
returns trigger
language plpgsql
set search_path = ''
as $$
begin
  if current_user not in ('authenticated', 'anon') then
    return new;
  end if;

  if old.fx_rate is not null
     and new.fx_rate is distinct from old.fx_rate
     and new.currency is not distinct from old.currency then
    raise exception 'fx_rate — курс первого сохранения: без смены валюты его менять нельзя'
      using errcode = 'check_violation';
  end if;

  if old.confirmed_at is not null
     and new.confirmed_at is not null
     and new.confirmed_at is distinct from old.confirmed_at then
    raise exception 'Сделка уже подтверждена: время подтверждения не перезаписывается, сначала снимите подтверждение'
      using errcode = 'check_violation';
  end if;

  return new;
end;
$$;

comment on function public.deals_once_rules() is
  'Правила «только один раз» для deals: fx_rate — курс первого сохранения, confirmed_at — подтверждение один раз (docs/once-rules.md)';

drop trigger if exists deals_once_rules on public.deals;
create trigger deals_once_rules
  before update on public.deals
  for each row
  execute function public.deals_once_rules();

commit;
