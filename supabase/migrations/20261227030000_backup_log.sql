SET lock_timeout = '5s';
-- вид: аддитивная
-- Журнал резервных копий базы: когда сделан бэкап, успешно ли, размер и имя файла.
-- Только новая таблица — существующие таблицы и данные не меняются.
--  * Читать могут все вошедшие пользователи (роль authenticated); анонимный ключ не видит ничего.
--  * Пишет только сервер бэкапа: он подключается основной строкой подключения к базе
--    (секрет GitHub, в репозитории его нет) как владелец таблицы, поэтому RLS его не ограничивает.
--    Сайт и API (anon, authenticated) писать не могут: нет прав и нет политик записи.
--    Ключ service_role не нужен и не используется.

begin;

create table if not exists public.backup_log (
  id          uuid primary key default gen_random_uuid(),
  created_at  timestamptz not null default now(),
  status      text not null default 'ok' check (status in ('ok', 'error')),
  size_bytes  bigint check (size_bytes >= 0),
  file_name   text
);

comment on table public.backup_log is 'Журнал резервных копий: пишет сервер бэкапа (владелец таблицы, основная строка подключения), читают вошедшие пользователи';
comment on column public.backup_log.status     is 'ok — копия сделана, error — не удалась';
comment on column public.backup_log.size_bytes is 'Размер файла копии, байт';
comment on column public.backup_log.file_name  is 'Имя файла копии в хранилище';

alter table public.backup_log enable row level security;

-- Права: по умолчанию Supabase выдаёт anon и authenticated всё на новые таблицы — забираем.
revoke all on public.backup_log from anon, authenticated;
grant select on public.backup_log to authenticated;

-- Политика RLS (проверка на сервере, правило 4 CLAUDE.md). Политик записи нет — писать через API нельзя.
create policy "Журнал бэкапов: чтение для вошедших"
  on public.backup_log for select to authenticated using (true);

commit;
