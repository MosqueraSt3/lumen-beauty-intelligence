-- Read-only role for Lumen on the booking app's database. Idempotent; re-run after schema changes.
--
--   psql -v reader_password="$LUMEN_BOOKINGS_DB_PASSWORD" -f scripts/postgres/create_reader_role.sql
--
-- Privacy by design (ADR 0004): column-level grants. The role cannot read names, emails, phones,
-- birth dates, password hashes, avatars, free-text notes or cancellation reasons, so that data can
-- never reach Lumen, whatever its code does. New tables and columns are not granted automatically.

select 'create role lumen_reader login'
where not exists (select from pg_roles where rolname = 'lumen_reader')
\gexec

alter role lumen_reader with login password :'reader_password' connection limit 3;
alter role lumen_reader set default_transaction_read_only = on;
alter role lumen_reader set statement_timeout = '60s';

revoke all on all tables in schema public from lumen_reader;
grant connect on database lashes_studio to lumen_reader;
grant usage on schema public to lumen_reader;

grant select (id, client_id, staff_id, service_id, starts_at, ends_at, status, is_retouch,
              price_charged, deposit_amount, fine_amount, source, created_at, updated_at)
    on bookings to lumen_reader;
-- anonymized_at only says that the client's data was erased (a date, nothing about her).
grant select (id, role, created_at, anonymized_at) on users to lumen_reader;
grant select (id, is_active, is_partner, commission_pct, created_at) on staff to lumen_reader;
grant select (id, category_id, name, duration_minutes, price, retouch_price, retouch_interval_days,
              requires_patch_test, is_active, created_at)
    on services to lumen_reader;
grant select (id, name, slug, display_order) on service_categories to lumen_reader;
grant select (id, staff_id, slot_date, start_time, end_time, is_blocked)
    on availability_slots to lumen_reader;
grant select (id, staff_id, booking_id, rating, is_visible, created_at) on reviews to lumen_reader;

-- Finances (ADR 0008): amounts, dates and percentages only. Not granted: expense names (they can name a
-- person), report notes, and anything about the owner's personal withdrawals.
grant select (id, year, month, period) on financial_reports to lumen_reader;
grant select (id, report_id, staff_id, date, amount) on daily_incomes to lumen_reader;
grant select (id, report_id, amount) on report_expenses to lumen_reader;
grant select (report_id, savings_pct, reinvestment_pct, supplies_pct, supplies_balance, supplies_deductions)
    on report_configs to lumen_reader;
