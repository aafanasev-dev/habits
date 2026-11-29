# Google sign-in setup

The app signs users in with Google (OpenID Connect). One OAuth client can serve both
local development (`http://localhost:8000`) and production (`https://habits.cloudopen.space`).

## 1. Create a Google Cloud project

1. Open <https://console.cloud.google.com/> and sign in.
2. Use the project picker at the top → **New project** → name it, for example `habits` → **Create**.
3. Make sure the new project is selected.

## 2. Configure the consent screen

1. Go to **APIs & Services → OAuth consent screen**. In the new console this is **Google Auth Platform → Branding / Audience / Data access**.
2. User type: **External**.
3. Fill in:
   - App name: `Habits`
   - User support email: your email
   - Developer contact email: your email
   - Optional: app home page `https://habits.cloudopen.space` and authorized domain `cloudopen.space`
4. Scopes (**Data access**): add `openid`, `.../auth/userinfo.email` and `.../auth/userinfo.profile`. These are non-sensitive scopes, so Google does not need to verify the app.
5. Audience / test users: while the app is in **Testing** mode, only listed test users can sign in. Add your own Google account and anyone else who should test.

## 3. Create the OAuth client

1. Go to **APIs & Services → Credentials → Create credentials → OAuth client ID**. In the new console this is **Google Auth Platform → Clients → Create client**.
2. Application type: **Web application**. Name: `Habits web`.
3. **Authorized JavaScript origins**:
   ```
   http://localhost:8000
   https://habits.cloudopen.space
   ```
4. **Authorized redirect URIs**:
   ```
   http://localhost:8000/auth/google/callback
   https://habits.cloudopen.space/auth/google/callback
   ```
   These must match exactly: scheme, host, port, path, and no trailing slash.
5. Click **Create** and copy the **Client ID** and **Client secret**.

If you run locally on another port, add that origin and redirect URI too, for example `http://localhost:8080/auth/google/callback`.

## 4. Put the credentials into `.env`

```
GOOGLE_CLIENT_ID=1234567890-xxxxxxxx.apps.googleusercontent.com
GOOGLE_CLIENT_SECRET=GOCSPX-xxxxxxxxxxxx
```

`BASE_URL` decides which redirect URI the app sends to Google:

| Where | `BASE_URL` |
|---|---|
| Local | `http://localhost:8000` |
| Production | `https://habits.cloudopen.space` |

Use a long random `SECRET_KEY` in production:
`python3 -c "import secrets; print(secrets.token_urlsafe(32))"`.

## 5. Production notes (habits.cloudopen.space)

- Google accepts plain `http` redirect URIs only for `localhost`. The production domain **must use HTTPS**.
  Put a TLS-terminating reverse proxy in front of the container. Example with Caddy, which gets certificates automatically:
  ```
  habits.cloudopen.space {
      reverse_proxy 127.0.0.1:8000
  }
  ```
  With nginx, also forward `X-Forwarded-Proto` and `X-Forwarded-For`. The container already runs Uvicorn with `--proxy-headers`.
- When `BASE_URL` starts with `https://`, session cookies are marked `Secure` automatically.
- The app is invite-only. Set `ADMIN_EMAILS` to your Google email. Admins can always sign in.
  They add other people at `/admin`, either by email or with a one-time invite link (`BASE_URL/invite/<code>`).
- Google's Testing mode and the app's allow-list are separate gates. While the consent screen is in Testing,
  an invited person must also be a Google test user. Publish the app to drop that requirement.
- Keep `DEV_LOGIN=false` in production.
- When you are ready for other people to sign in, publish the app (**Audience → Publish app**).
  Otherwise only the test users can sign in, and in Testing mode sign-ins expire after 7 days.

## Troubleshooting

| Error | Cause |
|---|---|
| `redirect_uri_mismatch` | The redirect URI shown in the error is not in the client's list. Check `BASE_URL`: an `http` vs `https` mismatch is the usual cause behind a proxy. |
| `access_denied` / "app has not completed verification" | Your account is not a test user while the app is in Testing mode. |
| `Google sign-in failed: mismatching_state` | The session cookie was lost between redirect and callback. Open the app on exactly the `BASE_URL` host (not `127.0.0.1` when `BASE_URL` says `localhost`). |
