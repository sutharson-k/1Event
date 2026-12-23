# Operations: background functions

Four Catalyst functions run beside the API. Registration never depends on them. Console steps come from the official docs (read 23 December 2026). **Unverified** marks anything the docs don't settle; nothing here has been run on the live project yet.

| Function | Type | Started by | Does |
|---|---|---|---|
| `signup_validation` | Basic I/O | Custom User Validation, at first sign-up | Accepts only addresses at exactly `rmkcet.ac.in`, with the App User role. Any error or malformed request is refused. |
| `notifications` | Event | Signals rules on the Data Store | Registration confirmed, event submitted for approval, event cancelled, event time changed |
| `reminders` | Job | Hourly cron | Event reminders, registration-closing reminders, email retries |
| `certificates` | Job | Daily cron | One PDF certificate for each registration marked present |

There is no `media_processing` function: the API already makes thumbnails, every photo already waits for a person to approve it, and `EventMedia` has no column to hold a moderation flag.

All services used (Functions, Signals, Job Pool, Cron, SmartBrowz PDF, Stratus, Mail) are listed as available in the India data center.

## Before deploying
1. Shared code is edited in `functions/_shared/common.py` and `backend/app/auth/college_email.py`. Copy it with `python functions/sync_shared.py`.
2. Run `backend/.venv/Scripts/python -m pytest functions/tests -q` from the project folder. It fails if a copy is out of date.
3. `catalyst.json` must list the four folder names in `functions.targets`, with `"source": "functions"`. Don't list `_shared` or `tests`.

## Environment variables
Set them in the console: Serverless > Functions > the function > **Configuration** > **Create Variable**. The config files leave `env_variables` out on purpose: the CLI sends whatever is listed there, even an empty list, and that may replace console values (**unverified**).

| Variable | Functions | Value |
|---|---|---|
| `ZOHO_CATALYST_ZCQL_PARSER` | notifications, reminders, certificates | `V2` (the docs ask for it in function code) |
| `MAIL_ENABLED` | notifications, reminders | `1` turns email on. Anything else keeps it off. |
| `MAIL_FROM` | notifications, reminders | The approved sender. Email stays off without it. |
| `STRATUS_BUCKET` | certificates | The same private bucket the API uses. Certificates wait as `pending` without it. |

## Custom User Validation
1. Deploy `signup_validation`.
2. CloudScale > Authentication: turn on **Public Signup**. Custom User Validation needs it, and turning it off also turns validation off.
3. Open **Whitelisting** and click the toggle next to **Custom User Validation**.
4. Choose `signup_validation` from the dropdown.
5. Use **JSON Validation** to copy the sample input. Test the function with it: a `rmkcet.ac.in` address must return `"status": "success"` and any other address `"failure"`.
6. Click **Configure**.
7. Try a real sign-up with an outside address and confirm it is refused.

It runs only at first sign-up. People who already have an account, and probably those added from the console (**unverified**), are not checked, so the API checks the address on every student request as well. The role name `App User` comes from Zoho's Java sample. Check the role of the first accepted user under User Management.

## Signals rules
1. Signals > Publishers > **Add Publisher** > Catalyst Publishers > CloudScale Data Store. Fill in the details and save.
2. Rules > **Add Rule** > **Choose Events**. Create one rule for each line:

| Rule | Event | Filter: "Events matching certain conditions" |
|---|---|---|
| `registration_added` | Row Insert (`row_inserted`) | `seat_key` is not empty |
| `registration_changed` | Row Update (`row_updated`) | `seat_key` is not empty (team members are confirmed by an update) |
| `event_changed` | Row Update (`row_updated`) | `publication_status` is not empty |

3. **Choose Target** > consumer type Function > `notifications`.
4. Dispatch policy **Instant**, retries 5, frequency **Auto**. In Target Input, send the complete event schema.
5. **Save**.

**Unverified:** the docs give the outer payload (`events[].data`) but no sample for Data Store rows, and don't say whether a rule can be limited to one table or whether an update carries every column. The function recognises rows by their column names, ignores all others, and reads everything else from the database, so a rule without a filter is safe but runs more often. After the first real registration, check in Signals > Logs that `data` contains `ROWID` and `seat_key`. If an update carries only changed columns, remove the filters on the two update rules.

Rules can't be edited in Production, only enabled or disabled. Change them in Development and deploy.

## Job pool and schedules
1. Job Scheduling > Job Pool > **Create Job Pool**. Name `eventhub_jobs`, type Function. Its memory must be larger than that of both functions together: 1 GB is enough for two functions at 256 MB.
2. Job Scheduling > Cron > Pre-defined > **Create Cron**, format Cron Expression, time zone Asia/Kolkata:

| Cron | Expression | Target function |
|---|---|---|
| `reminders_hourly` | `0 * * * *` | `reminders` |
| `certificates_daily` | `30 6 * * *` | `certificates` |

3. Click **Next**, choose `eventhub_jobs` and the target function. Under **Show Advanced Options** set 2 retries, 15 minutes apart. Click **Create**.
4. **Submit Job** runs it at once. **Execution History** shows the result.

## What each job does
**Reminders** go to confirmed registrations for events starting within 24 hours, once per start time. People who registered in the last 24 hours before the start are skipped, because their confirmation just told them. Closing reminders are in-app only and go to eligible students without a registration when registration closes within 24 hours, was open for at least two days and has seats left.

**Time changes** are found by comparing the event's time with the `When:` line in the last message each student received. The API's confirmations have no such line, so `notifications` adds it, and `reminders` adds any that were missed. A time changed before that line is added is not noticed. A change of venue alone sends nothing.

**Certificates** cover events that ended in the last 90 days, have certificates switched on and were not cancelled. Attendance marked later than that gets none. A student without a name in their profile waits as `pending`. Changing attendance to absent does not withdraw a certificate that was already issued. PDFs are stored at `certificates/{event}/{code}.pdf`; keep the bucket private.

## Email
Email is off until the college approves a sender. To turn it on:
1. CloudScale > Mail: add and verify both the sender address and its domain. Public addresses such as Gmail can't be used.
2. Set `MAIL_FROM` and `MAIL_ENABLED=1` on `notifications` and `reminders`.

`Notifications.delivery_status` is `in_app` (no email wanted), `pending`, `sent`, `failed` or `expired`. Rows written by the API start as `pending` even while email is off. When email is turned on, those from the last two days are sent and older ones expire.

## Failures and retries
- **Email:** every attempt is counted before sending. `reminders` retries `pending` and `failed` rows each hour, up to 5 attempts. An email is dropped as `expired` after two days, or when it is no longer true (event over, cancelled or moved). To retry one by hand, set `attempts` to 0 and `delivery_status` to `failed`. If a send succeeds but saving `sent` fails, that person gets the email twice.
- **Signals:** if a row can't be processed the function ends as a failure. Whether Signals then redelivers is **unverified**: the docs describe retries for events that fail to reach the target. Repeats are harmless.
- **Jobs:** a failed or timed-out run is retried by the job settings, and the next scheduled run also catches up. Each run has 15 minutes and stops with one minute left. `certificates` stops after 3 failures in a row, since that usually means SmartBrowz or Stratus is down.

## Logs
DevOps > Logs > Application Logs, then choose the function and level. Signals has its own Logs page for deliveries. Our log lines contain row IDs, counts and error codes, never addresses or names. Useful searches: `email failed`, `signal row failed`, `certificate failed`, `run failed`, `ok=False`.

## First Super Admin
Nobody can grant themselves a role in the app, so the first Super Admin is added by a project owner, once per environment:
1. The person signs up on the site with their college address. This creates an ordinary App User.
2. In the console, copy their user ID from CloudScale > Authentication > User Management.
3. Add a row to `RoleAssignments`: `assignment_key` = `{user ID}:super_admin:0`, `user_id`, `email`, `role_name` = `super_admin`, `active` = true, `granted_by` = `setup`, `created_at` = now in milliseconds. Leave `department_id` empty.
4. Add an `AuditLogs` row with `action` = `staff.granted`.

The role works only after they verify their email. They add everyone else from Staff in the dashboard.
