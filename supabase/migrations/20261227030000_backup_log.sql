SET lock_timeout = '5s';
-- вид: аддитивная
-- Журнал резервных копий базы: когда сделан бэкап, успешно ли, размер и имя файла.
-- Только новая таблица и новая роль — существующие таблицы и данные не меняются.
--  * Читать могут все вошедшие пользователи (роль authenticated); анонимный ключ не видит ничего.
--  * Писать может только сервер бэкапа — отдельная роль backup_writer (только INSERT в эту таблицу).
--    Сайт и API (anon, authenticated) писать не могут: нет прав и нет политик записи.
--    Ключ service_role не нужен и не используется. Пароль роли в миграцию не входит:
--    его задают отдельно в SQL Editor (ALTER ROLE backup_writer LOGIN PASSWORD '…'), хранят только на сервере бэкапа.

begin;

do $$
begin
  if not exists (select 1 from pg_roles where rolname = 'backup_writer') then
    create role backup_writer nologin;
  end if;
end
$$;

comment on role backup_writer is 'Сервер бэкапа: только запись в public.backup_log';

create table if not exists public.backup_log (
  id          uuid primary key default gen_random_uuid(),
  created_at  timestamptz not null default now(),
  status      text not null default 'ok' check (status in ('ok', 'error')),
  size_bytes  bigint check (size_bytes >= 0),
  file_name   text
);

comment on table public.backup_log is 'Журнал резервных копий: пишет сервер бэкапа (роль backup_writer), читают вошедшие пользователи';
comment on column public.backup_log.status     is 'ok — копия сделана, error — не удалась';
comment on column public.backup_log.size_bytes is 'Размер файла копии, байт';
comment on column public.backup_log.file_name  is 'Имя файла копии в хранилище';

alter table public.backup_log enable row level security;

-- Права: по умолчанию Supabase выдаёт anon и authenticated всё на новые таблицы — забираем.
revoke all on public.backup_log from anon, authenticated;
grant select on public.backup_log to authenticated;

grant usage on schema public to backup_writer;
grant insert on public.backup_log to backup_writer;

-- Политики RLS (проверка на сервере, правило 4 CLAUDE.md)
create policy "Журнал бэкапов: чтение для вошедших"
  on public.backup_log for select to authenticated using (true);

create policy "Журнал бэкапов: запись сервера бэкапа"
  on public.backup_log for insert to backup_writer with check (true);

commit;
