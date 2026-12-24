# VAKA Sentry Setup and Verification

## Backend environment

Set these values in the local/deployment environment (do not commit `.env`):

```dotenv
SENTRY_DSN=<backend-project-dsn>
SENTRY_ENVIRONMENT=development
SENTRY_TRACES_SAMPLE_RATE=0.0
```

Use `staging` or `production` for the corresponding deployment. The backend SDK sends errors at the default error sample rate (100%). Performance tracing remains disabled by default because `SENTRY_TRACES_SAMPLE_RATE=0.0`.

The backend patch keeps the internal user ID only. Email, username, IP address, phone number, request bodies, cookies, non-allowlisted headers, query strings, and URL fragments are not sent. Request method and query-free absolute URL are retained. Stack traces remain enabled. The SDK's structured `data_collection` configuration is documented at https://docs.sentry.io/platforms/python/configuration/options/.

## Automated tests

From `backend/` with the project virtual environment active and a working test database/PostGIS:

```powershell
python -m pytest tests/test_sentry_context.py tests/test_captcha_security.py tests/test_global_exception_handler.py -v
```

## Send a deliberate Sentry event

From `backend/`:

```powershell
python manage.py send_sentry_test_event
```

The command refuses to send if `SENTRY_DSN` is missing, and refuses to send to `SENTRY_ENVIRONMENT=production` unless `--allow-production` is explicitly supplied. It emits a labelled `RuntimeError` with the tag `vaka_sentry_test=true`. Open the matching Sentry project, select the configured environment, and verify the issue/event and stack trace. Keep a screenshot showing the issue title, environment, event details, and stack trace as acceptance evidence.

## Email alert

Email notifications are configured in Sentry, not in Django source code:

1. Open the VAKA Sentry organization and navigate to **Monitors > Alerts > Create Alert**.
2. Select the backend project as the source (and add the frontend project once it is connected).
3. Use the trigger **A new issue is created**. Filter to `staging`/`production` and `error` where appropriate.
4. Under **Then**, choose **Notify on preferred channel** and select the intended team/member. Sentry delivers this using each recipient's notification preferences.
5. For each intended recipient, open **Account Settings > Notifications > Alerts** and enable email as the notification channel (or email plus Slack, if desired).
6. Save the alert, generate a test event, and verify both the alert run and the received email.

## Telegram alert

Telegram delivery is an organization-level Sentry integration, not a Django SDK setting. Sentry documents a third-party integration called **Telegram Alerts Bot** (created and supported by Alex Soqoor):

1. An organization Owner, Manager, or Admin opens **Organization Settings > Integrations > Integrations**.
2. Install and configure **Telegram Alerts Bot** using its current installation guide.
3. Add the Telegram integration as an action in the same issue alert (or a dedicated Telegram alert).
4. Generate a test event and verify the message arrives in the intended private chat/group.

This Telegram integration is third-party, not maintained by Sentry. Review its permissions and data handling before enabling it. Do not put Telegram bot tokens in source control or frontend code. Sentry's alert actions are documented at https://docs.sentry.io/product/monitors-and-alerts/alerts/create-alerts/ and its Telegram integration at https://docs.sentry.io/integrations/notification-incidents/telegram-alerts-bot/.

## Frontend and unified visibility

The supplied backend archive contains no frontend source tree or `package.json`, so this patch cannot safely add the JavaScript SDK to the frontend. Connect the frontend to the **same Sentry organization** as the backend. Prefer separate Sentry projects (`vaka-backend` using the Python SDK and `vaka-frontend` using the SDK for the actual frontend framework); both projects can be viewed and alerted on from the same organization. Add both projects to the relevant alert rules/dashboard.

A frontend source archive (including `package.json` and the app entry/config files) is required to produce a framework-correct frontend patch. Do not guess between React/Vite, Next.js, Vue, or another framework.

## Acceptance evidence checklist

- [ ] Backend unhandled DRF exceptions create Sentry events.
- [ ] Unhandled Django `/api/` exceptions create Sentry events.
- [ ] Event includes a stack trace.
- [ ] Authenticated events contain only the internal user ID in `user`.
- [ ] Event includes request method and URL without query/fragment.
- [ ] Request body, cookies, sensitive headers, and user profile fields are absent/redacted.
- [ ] Frontend project sends a test event to the same Sentry organization.
- [ ] Email alert is received.
- [ ] Telegram alert is received.
- [ ] Screenshot of the labelled test event is attached to the PR/evidence.
