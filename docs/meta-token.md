# How to get access to the Meta Ad Library API

The token is needed only for the `collect` step (the list of ads). Videos are downloaded without a token.

Meta's interface changes, so button names may differ. The official page: https://www.facebook.com/ads/library/api

## Steps

1. **Confirm your identity.** https://www.facebook.com/ID — an ID document and your country of residence. Without this the API returns an access error. The check takes from a couple of hours to several days.
2. **Become a developer.** https://developers.facebook.com → "Get Started", accept the terms. Use the same account that passed the identity check.
3. **Create an app.** "My Apps" → "Create App". Any use case that gives access to the Marketing API or the Ad Library API works (for example "Other" or "Create & manage ads"). The app does not have to be published; development mode is enough.
4. **Get a token.** https://developers.facebook.com/tools/explorer → choose your app → "Generate Access Token" (User Token). The Ad Library needs no extra permissions.
5. **Extend the token.** A token from the Explorer lives for about an hour. https://developers.facebook.com/tools/debug/accesstoken → paste the token → "Extend Access Token". A long-lived token lasts about 60 days, then repeat steps 4–5.
6. **Put it into `.env`.** Copy `.env.example` to `.env` and put the value into `META_ACCESS_TOKEN=`. The `.env` file is not tracked by git.

## Check

```bash
.venv/bin/python collector.py --pages 101709235817625 --countries DE --status ACTIVE --max 5
```

It should print a line ending in `всего 5` ("5 in total"; the scripts' output is in Russian).

## If it does not work

- **An error about identity confirmation**: step 1 is not finished, or it was done on a different account.
- **The app is blocked or restricted**: create a new app. If it happens again, check that the developer account is verified (phone, email).
- **The token stopped working**: it has expired, repeat steps 4–5.
- **Little data**: the API returns reach and breakdowns only for EU countries and the UK. For other countries the library holds only political ads.

## What the API does not return

Video files. The response only has `ad_snapshot_url`, a link to the ad preview page. That is why videos are downloaded in a separate `download` step from the public Ad Library through a browser (Playwright), without a token. Read Meta's terms for the Ad Library before any public use.
