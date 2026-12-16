# Running Tablecall

## What is live

The public project guide operates on-device. The server and social worker require separate activation. Never call a directory entry based solely on its name or a historical inspection record. Never use customer allergy data for outreach or creative material.

## One service and one volume

The Dockerfile builds a static UI and a non-root Python 3.12 runtime with FFmpeg. The service starts the web worker and, when enabled, one Studio process. Use one replica, an HTTPS reverse proxy and a persistent local volume writable by UID 1000 mounted at /data. No external database or paid text or image generation is required for routine rendering. The application uses SQLite WAL. Do not put its files on a shared network filesystem.

For a local container check, run

```sh
docker build -t tablecall:local .
docker run --name tablecall-local -p 127.0.0.1:3000:3000 -v tablecall-dev:/data -e STUDIO_ENABLED=yes tablecall:local
```

Check `curl -fsS http://127.0.0.1:3000/health` on the host. In a running container use `docker exec tablecall-local python -m studio report`. A successful restart preserves the current batch and private state. Use the same volume and encryption secret after redeploying. Do not publish development volumes or restore them into a live service.

A Render Blueprint is supplied in render.yaml for a paid, persistent service. It is a deployment option only. A subscription entails ongoing charges. Obtain authorization before starting one. If approved, connect the repository to a Render account controlled by the owner, inspect the Blueprint quote and volume permissions, and deploy main. Check the assigned HTTPS address from a separate network. The Blueprint auto-generates strong TABLECALL_SECRET and STUDIO_PASSWORD values. The service uses RENDER_EXTERNAL_URL or an explicit PUBLIC_ORIGIN. All provider switches default off. The blueprint enables local content creation. Confirm render time, memory and storage on the actual host. Do not infer host capacity from a different computer.

For another host set PUBLIC_ORIGIN to exactly the HTTPS origin with no path, TABLECALL_SECRET to a stable high-entropy random string of at least 32 characters, DATA_DIR to the private persistent directory and PORT to the internal service port. TABLECALL_KEY, if provided, is a Fernet key and takes precedence over TABLECALL_SECRET. A changed key stops startup. Keep the original in the platform secret store. Authenticated webhooks must reach the canonical origin directly. Avoid request-body logging, path logging for /voice and /media, or third-party page scripts. Configure TLS, host firewall, reasonable per-IP rate limits and a short retention period for provider logs and backups. The internal web process does not terminate TLS.

## Read-only launch checks

Use `python -m ops.readiness` on the service volume for a redacted report. It checks actual call opportunities, attempt reservations, local worker health, rendered checksums and observed results. The optional `--remote` flag adds GET requests to the configured HTTPS site and Twilio’s number inventory. An externally verified caller ID can be absent from the owned-number list. The command neither places calls nor publishes media. A positive preflight still requires a willing partner, confirmed cost limits and a real delivery check. Missing measurements stay null.

## Before a restaurant call

For one pilot, use the [private invitation workflow](RESTAURANTS.md). The direct enrollment command below supports pre-existing written business authorization. Only use recurring windows if explicitly approved. Otherwise keep activation limited to one attempt.

1. Contact the business through a public, verified channel, without sharing any diner's details. Confirm the business, authorized contact, direct SF business number, menu terms, preferred off-peak days and hours. Obtain specific prior permission to receive an automated allergy call and process speech. Record a secure evidence reference and expiration. Verify relevant law and provider conditions for this use, including artificial voice, disclosures and consent. An inbound form, a public phone number or a diner’s permission alone is insufficient.
2. A short introduction for the partner is “We’re testing a service that asks a few allergy questions for diners. Would your team be willing to take one clearly identified automated test call at a time you choose? We ask before transcribing, read back the answers and share confirmed wording privately for seven days. You can decline or opt out.” Confirm whether any provider-level records need additional disclosure. Don’t represent the service as a certification program.
3. Securely configure TWILIO_ACCOUNT_SID, TWILIO_AUTH_TOKEN and TWILIO_FROM on the host. The token must be available to the server for local signature verification. Proxy placeholders alone will not work. Use a voice-capable authorized number, limit geographical permissions, disable auto recharge and set provider-side billing limits. Trial accounts can require verified destinations and can add a spoken trial notice. Do not silently bypass either rule.
4. Review the number against the restaurant’s own site. Run `python -m tablecall.ops list` to find the directory ID. The following command uses shell variable names only. The permission value must be a non-personal reference, never a transcript, email or private document. The chosen time window and menu terms must be agreed with that business.

```sh
python -m tablecall.ops approve --place "$PLACE_ID" --number "$LOCAL_BUSINESS_LINE" \
 --source "$BUSINESS_HTTPS_PAGE" --permission "$PERMISSION_REFERENCE" \
 --start "$START_PT" --end "$END_PT" --days "$DAYS" --valid-days 1 \
 --dishes "$VERIFIED_MENU_ITEM" --verified-business-consent
```

Times use HH:MM Pacific, within 09:00–20:00. Days use digits from 0 for Monday to 6 for Sunday. Omit --dishes to accept only whole-kitchen calls. Resetting an existing opt-out is deliberately not exposed. Retire a participant with `python -m tablecall.ops stop "$PLACE_ID"`.

5. Confirm provider pricing and a finite allowance first. Set CALL_LIMIT to 1 for the pilot and CALLS_ENABLED to yes. The limit counts lifetime reserved attempts on this volume, including ambiguous network failures. It is not a dollar limit. Do not replace this volume to reset spend. No automatic redial. A location receives at most one attempt per 24 hours. The requested ring timeout is 24 seconds and the call limit is 280 seconds. The provider may add a few seconds to the ring period. See the [published voice API schema](https://github.com/twilio/twilio-oai/blob/main/spec/json/twilio_api_v2010.json).
6. On a phone, pick the agreed place, allergy and menu item or whole kitchen. Review the exact questions and tap to consent. Reopen My requests in that browser. A staff member must affirm by keypad before transcribing. They can press 9 to opt out. If nobody answers, leave each question unanswered. For unclear speech, do not infer an answer. If a provider timeout leaves the outcome unknown, check Twilio before further action.

## Required call evidence

When calling is enabled the web service checks finished attempts against the provider log in a separate task. It compares account, caller, recipient, direction, status and duration. Missing logs and prices are retried with increasing intervals until deletion or expiry. The interface displays a matched time once the provider details agree. An inconsistency with the number, account, direction or conversation status withholds the reply and stops automatic checks for that record. Pause calls and investigate in the provider console. Do not treat the matching check as verification of any kitchen practice. An opt-out or deletion is never undone by an in-flight lookup.

Check the call in Twilio by timestamp, final 10 SID characters, identity and duration. Run `python -m tablecall.ops audit --reconcile` before expiry. This validates the provider record and stores the voice cost when returned. Verify speech and TTS charges against billing separately. Compare the private receipt with the staff role, opt-in time, questions, confirmed readbacks, open questions and first result-open time. The opened event means the browser displayed a result. It cannot establish comprehension or usefulness. Ask the willing staff member to confirm transcription accuracy for the pilot. Keep redacted evidence outside Git. Don’t preserve or publish transcripts past the stated retention. Stop calling with CALLS_ENABLED=no and check the provider for any already active call.

## Instagram and Studio

Create a dedicated public Tablecall professional account under the owner’s control. Complete age, email, phone, recovery and two-factor verification using real owner information. Set the bio link to the server’s /ig route. The Pages guide does not accept Reel attribution codes. An example bio for a limited pilot is “San Francisco food allergy questions. Build your list and check with the kitchen before you order. Calling at participating locations only.”

Create a Meta app using Instagram Login. Connect the specific professional account, accept required tester invitations and obtain a long-lived user token. Confirm current Instagram basic, content publishing and insights permissions, account roles, review requirements and API version. The server uses graph.instagram.com, not Facebook Page access tokens. Verify against [Meta’s Instagram Platform documentation](https://developers.facebook.com/docs/instagram-platform/) before enabling. These integrations require a real account test.

| Variable | Effect |
| --- | --- |
| IG_USER_ID, IG_USERNAME, IG_ACCESS_TOKEN | Instagram Login user ID, dedicated username containing tablecall and long-lived token. Identity must match /me. |
| IG_VERSION | Graph version, default v27.0. Confirm support when issuing credentials. |
| IG_PUBLISH_EDGE | Defaults to mediapublish for the Instagram Login SDK. Set media_publish only after confirming the path for the exact app version. Never try both after a timeout. |
| STUDIO_PASSWORD | At least 24 random characters. Dashboard username is studio. |
| STUDIO_ENABLED | yes starts the daily worker with the web service. |
| BIO_LINK_CONFIRMED | Exact public HTTPS origin followed by /ig, only after verifying the profile link. |
| PUBLISH_ENABLED | yes permits publication to the checked account. Leaving it unset makes drafts only. |

Run `python -m studio account` to check the professional profile. This binds the volume to the verified account ID and username and stores its token encrypted. Keep the same identity when rotating tokens. A rename or transfer requires operator review before migrating that binding. Never overwrite campaign attribution across profiles. Reconcile profile ownership, trial posts and eligibility before publishing. Inspect all three drafts on /studio and confirm the external media origin is accessible. The service requests the platform’s AI disclosure flag and includes a plain-language description in every caption. If a website is returned by the API, it must agree with the declared profile link. Check the current [API contracts and remaining uncertainties](PROVIDERS.md). The host uses time-limited, random paths for Meta ingestion. It checks source file hash, landing page and media access before creating a container. A container is not a post.

For a one-off launch with publishing enabled, stop only the Studio worker (STUDIO_ENABLED=no, keep the web process running), then run `python -m studio launch` in the same deployment. This publishes up to today's three slots without waiting for scheduled times. Run this only when the owner authorizes the launch. A lock prevents simultaneous CLI and worker publishing. For daily service enable STUDIO_ENABLED=yes. See [creative operations](STUDIO.md) for production checks and narration maintenance. Normal slots are 08:15, 12:15 and 17:15 Pacific, with at least 90 minutes between automatic posts. Missed slots can run later on the same date. Prior days are never backfilled. The worker attempts a token refresh after two days and then about monthly. Revocation or account challenges require owner action.

Check `python -m studio report` and the dashboard. For each published ID confirm the expected account, unique code and Reel type. Download the public links export on /studio or run `python -m studio links > public-links.json`. On a verification machine with the dev dependencies, Chromium and Instagram access, run `python -m studio.verify --links public-links.json`. It needs no production volume, credential or customer record. The check looks for the caption code and author in a visible article, tests normal signed-out playback for at least two seconds, and rejects duplicate posts. A check can add a view. Avoid repeated monitoring that inflates reach. It checks a visible video in a fresh signed-out context and fails closed on login walls, redirects and mismatched durations. Confirm each permalink independently on a signed-out phone too. The Graph API response alone is not evidence of public playback. Store only the public links and observation times. Do not bypass a challenge.

## Recovery and manual work

- Set PUBLISH_ENABLED=no to stop new uploads and publication. Inspect any interrupted media_publish in Instagram. A sending state checks recent captions for the exact code. The service won't repeat an ambiguous publish POST. Resolve orphaned or rejected containers manually before reissuing work. Never assume a timeout means failure.
- If the platform rejects a metric it stays unavailable. Check permissions, API version and last refresh. A missing worker heartbeat, repeated processing state, token expiry, access challenge or container error needs operator review. Keep an eye on the provider's own health, storage, spending and log alerts. /health covers the diner worker. The Studio panel has its own heartbeat.
- Rendered files are retained for about eight days when the worker runs. Requests expire after seven days. Campaign counters expire after 180 days. Audit retention at all downstream providers separately. Back up only what is needed, encrypt it and honor deletions.
- Refresh official contact evidence, menu facts, standard scripts and partner permission regularly. Review low-confidence speech and editorial quality with consent. Maintain the library as audience questions change. No system here validates medical safety.
