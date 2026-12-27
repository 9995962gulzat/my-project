# Резервные копии «Агро P&L»

## Что и когда
- **Когда:** каждую ночь в 03:00 по Алматы (UTC+5; в cron — `0 22 * * *` UTC) и вручную кнопкой
  *Actions → Backup → Run workflow*. GitHub может запустить ночной прогон с задержкой.
- **Кто:** GitHub Actions, `.github/workflows/backup.yml`.
- **Что в архиве** `agro-pl-YYYYMMDD-HHMMSSZ.tar.gz.gpg` (время в имени — UTC):

  | Файл | Что это |
  |---|---|
  | `schema.sql` | схема `public` боевой базы (`pg_dump --schema-only`) |
  | `data.sql` | данные `public`: `deals`, `calendar_settings`, `backup_log` (`pg_dump --data-only`) |
  | `auth.sql` | данные `auth.users` и `auth.identities` — без них сделки потеряют владельцев (`deals.user_id`) |
  | `repo.bundle` | `git bundle` всего репозитория: все ветки и теги с полной историей |
  | `MANIFEST.txt` | время, версии сервера и `pg_dump`, коммит; без данных |

  `pg_dump` — той же major-версии, что Postgres в Supabase (workflow узнаёт версию сервера и ставит клиент из PGDG).
- **Загруженных файлов в сервисе нет:** Supabase Storage не используется, поэтому в копии их тоже нет.
- **Шифрование:** `gpg --symmetric --cipher-algo AES256` паролем из секрета `BACKUP_PASSPHRASE`.
  Без пароля архив не открыть.
- **Где лежит:** Backblaze B2, приватный бакет `agro-pl-backup-gulzat`, папка `backups/`,
  S3 endpoint `https://s3.eu-central-003.backblazeb2.com`.
- **Сколько хранится:** 30 последних копий; более старые тот же workflow удаляет из бакета (все версии файла).
- **Журнал:** после загрузки — строка в `backup_log` (`status = 'ok'`, `size_bytes`, `file_name`);
  при любой ошибке — строка `error`, и прогон в Actions красный. На сайте внизу «Мои сделки» — строка
  «Последняя успешная копия: дата время (Алматы)»; старше 2 суток — предупреждение, копий нет — «копий пока нет».

## Где секреты и ключ (значения здесь не пишутся)
| Что | Где хранится |
|---|---|
| `SUPABASE_DB_URL` — строка подключения к боевой базе (Session pooler) | GitHub → Settings → Secrets and variables → Actions; исходник — панель Supabase → Connect |
| `B2_KEY_ID`, `B2_APP_KEY` — ключ приложения B2 с доступом к бакету | GitHub Secrets; создан в панели Backblaze → Application Keys |
| `BACKUP_PASSPHRASE` — пароль шифрования архивов | GitHub Secrets **и** менеджер паролей владельца |

Пароля шифрования нет ни в коде, ни в самом архиве. **Если он потерян — ни одну копию не расшифровать.**
GitHub не показывает значение секрета после сохранения, поэтому копия в менеджере паролей обязательна.
Ключ `service_role` в бэкапе не используется.

Репозиторий публичный, логи Actions видны всем: workflow ничего из базы не печатает, архив и дамп не
загружаются как artifact, временные файлы удаляются в конце прогона.

## Восстановление — вручную
Проверять восстановление — **только на копии базы, проекте Supabase `agro-pl-copy`**, не на боевой.
Нужны: `aws` (или веб-панель Backblaze), `gpg`, `psql` той же major-версии, что в MANIFEST.txt, `git`.

### 1. Скачать архив
Последний — с самым поздним временем в имени. Через веб-панель Backblaze: *Buckets → agro-pl-backup-gulzat →
Browse Files → backups/* → скачать. Или через aws cli (ключи B2 — в переменные окружения этого терминала,
не в файлы репозитория):
```bash
export AWS_ACCESS_KEY_ID=…  AWS_SECRET_ACCESS_KEY=…            # ключ B2 (из Backblaze), не коммитить
export AWS_REQUEST_CHECKSUM_CALCULATION=when_required AWS_RESPONSE_CHECKSUM_VALIDATION=when_required
E=https://s3.eu-central-003.backblazeb2.com
aws s3 ls s3://agro-pl-backup-gulzat/backups/ --endpoint-url $E
aws s3 cp s3://agro-pl-backup-gulzat/backups/agro-pl-YYYYMMDD-HHMMSSZ.tar.gz.gpg . --endpoint-url $E
```

### 2. Расшифровать и распаковать
```bash
gpg --decrypt -o backup.tar.gz agro-pl-YYYYMMDD-HHMMSSZ.tar.gz.gpg   # спросит пароль из менеджера паролей
mkdir restore && tar -xzf backup.tar.gz -C restore && cat restore/MANIFEST.txt
```
Папку `restore/` и `backup.tar.gz` держите вне репозитория и удалите после проверки — там данные в открытом виде.

### 3. Восстановить базу в `agro-pl-copy`
Строка подключения — из панели **проекта `agro-pl-copy`** (Connect → Session pooler). Перед каждой
командой проверьте, что в адресе ссылка на копию, а не на боевой проект.
```bash
COPY_DB_URL='postgresql://…agro-pl-copy…'   # только в этом терминале; не в .env и не в файлы
```
**Вариант А — копия, где уже применены миграции** (`supabase/migrations/` по порядку; так сейчас):
схема есть, нужны только данные. Сначала очистить таблицы копии (это стирает данные **копии**):
```bash
psql "$COPY_DB_URL" -v ON_ERROR_STOP=1 -c "truncate public.deals, public.calendar_settings, public.backup_log;"
psql "$COPY_DB_URL" -c "delete from auth.users where email like '%@%';"   # тестовые пользователи копии (identities удалятся каскадом)
```
Затем пользователи и данные, с отключёнными на сессию триггерами и проверками внешних ключей
(`deals_once_rules` не должен срабатывать на восстановлении):
```bash
psql "$COPY_DB_URL" -v ON_ERROR_STOP=1 --single-transaction \
  -c "set session_replication_role = replica" -f restore/auth.sql -f restore/data.sql
```
**Вариант Б — новый пустой проект** (боевой потерян): сначала схема, потом то же, что в варианте А
со второго шага. `CREATE SCHEMA public` в `schema.sql` выдаст «already exists» — это не ошибка:
```bash
psql "$COPY_DB_URL" -f restore/schema.sql
```
Вход через Google и по почте в новом проекте настраивается заново (Site URL, провайдеры — в панели Supabase).

### 4. Проверить
```sql
select count(*) from public.deals;               -- столько же, сколько на боевом на момент копии
select count(*) from auth.users;
select count(*) from public.deals d left join auth.users u on u.id = d.user_id where u.id is null;  -- 0: у всех сделок есть владелец
select relname, relrowsecurity from pg_class where relname in ('deals','calendar_settings','backup_log');  -- все true
```

### 5. Репозиторий
```bash
git clone restore/repo.bundle agro-pl-restored && git -C agro-pl-restored branch -a
```

### 6. Убрать за собой
```bash
rm -rf restore backup.tar.gz agro-pl-*.tar.gz.gpg && unset COPY_DB_URL AWS_ACCESS_KEY_ID AWS_SECRET_ACCESS_KEY
```

## Если прогон красный
1. Actions → Backup → упавший прогон: по названию шага видно, где упало (секреты, клиент Postgres, дамп, B2, журнал).
2. В `backup_log` появится строка `error` (если база была доступна); на сайте строка покажет последнюю **успешную** копию.
3. Частые причины: изменился пароль базы или ключ B2 (обновить секрет), бакет переименован, Supabase перешёл на новую major-версию (workflow сам поставит новый клиент).
