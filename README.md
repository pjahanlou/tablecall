# Tablecall

An allergy-question builder for San Francisco diners. The [public question guide](https://pjahanlou.github.io/tablecall/) helps you prepare specific questions for staff and copy them on your device. It does not place calls or report allergy safety. Always discuss your allergy directly with the kitchen before ordering.

## Project guide

Use Python 3.12, uv, Node 24 and npm. From the repository root, run

```sh
uv sync --frozen
npm ci --prefix web
. .venv/bin/activate
ops/build-guide.sh
pytest -q tests/test_guide.py
```

The guide build and browser tests require Chromium. Set CHROMIUM to its executable if it isn't /usr/bin/chromium. The generated web/guide directory is for the /tablecall/ path and contains no server credentials, call history or restaurant numbers. The guide is a separate build from the phone service. Favorites stay in browser storage. Choices are processed on device in the guide. Reuse choices in one tab, copy a list or show the kitchen a large-text card. Run `python -m ops.offline /tmp/Tablecall.html` with the environment activated for the single-file edition.

The public guide supports Add to Home Screen on compatible browsers. Open **How it works** and look for **Ready offline** after the first visit. Reopen the canonical guide URL in that browser to prepare questions without a connection. Offline access lasts until browser storage is cleared or evicted. External maps and sources need a connection. Only release files with matching SHA-256 hashes are precached. The worker ignores private routes, query strings and generated questions. Close all guide tabs to allow a new worker to replace an old one. The diner service never registers this worker.

For a release check, run `python -m ops.check_guide` with the development environment activated after building the guide. This serves the local guide over loopback, shuts down the server and reloads in an offline Chromium session. It opens all 100 listings at mobile widths, checks each address and permit, and compares 400 questions against both the server templates and staff cards. Add `--out /tmp/directory-checks.json` to create a new report. The test rotates examples across the 40 allergen choices. An additional 108 paths check every pair of follow-up questions and the corresponding staff cards. It does not place calls or access real customer data.

### Follow-up questions

Choose an allergy, switch to **Dish or ingredient** and open **Try a dish with follow-up questions**. For example, choose peanuts and tacos to ask about the salsa and what shares the blender. The library covers 108 pairs across 27 dishes and 18 allergy choices. Each dish is an example independent of any restaurant's menu. You can type another item or use whole-kitchen questions. A maximum of four questions applies to the complete list.

Dish prompts must match both the item and an allergy the diner chose. The ingredients question comes first to put the follow-ups in context. Editing the dish or allergies or switching to the whole kitchen clears the follow-ups. They never carry to another restaurant. In the call service, a menu term needs the restaurant's separate approval. Arbitrary speech from a visitor or a marketing campaign is never sent to the phone line.

## Directory provenance

There are 25 listings each for the Mission District, North Beach, Inner Sunset and Marina. These areas follow SF's analysis neighborhoods. Names, street addresses, permits and dates were checked against two [December 15, 2026 tables](https://github.com/royho1/sf-restaurant-safety-map/tree/84472df219dd0744ed921e9e4f17a58d43aa47ee/data/processed) derived from [SF DPH food inspection records](https://data.sf.gov/d/tvy3-wexg). The [data preparation](https://github.com/royho1/sf-restaurant-safety-map/blob/84472df219dd0744ed921e9e4f17a58d43aa47ee/scripts/clean_data.py#L168-L254) uses the permit number as the business ID. The selected restaurants have 82 last recorded inspections in 2026 and 18 in 2025. Display names and cuisines are editorial. The food images are AI-generated illustrations.

These records can establish only a historical listing. They cannot establish current business status, menu, willingness to take calls or allergy practices. The guide shows no inspection ratings. The app only offers a call after a separate verified enrollment. Use the following commands to reproduce the checks on the exact tables.

```sh
ref=84472df219dd0744ed921e9e4f17a58d43aa47ee
for name in restaurants inspections; do
  gh api -H 'Accept: application/vnd.github.raw+json' \
    "repos/royho1/sf-restaurant-safety-map/contents/data/processed/$name.csv?ref=$ref" \
    > "/tmp/tablecall-$name.csv"
done
.venv/bin/python -m ops.match_directory /tmp/tablecall-restaurants.csv /tmp/tablecall-inspections.csv
```

DM Sans and Fraunces are distributed under the SIL Open Font License. See web/public/licenses for notices.

## Diner service and Studio

The full application is a separate Python service. It serves the React build, processes signed phone callbacks and supports an optional Studio worker. The public Pages site cannot make calls, track conversions or publish videos. A server with persistent storage and a public HTTPS origin is required for those features. No partner enrollment or vendor secrets are included.

For local development, install FFmpeg, ffprobe, DejaVu Sans Mono Bold and Chromium. After the guide setup above, run these commands from the repo root with the virtual environment activated.

```sh
npm run build --prefix web
pytest -q
python -m studio draft
python -m studio report
python -m tablecall.ops audit
python -m ops.readiness
python -m ops.service
```

The default port is 3000. Check /health for the worker and directory size. To edit the UI with live refresh, run `npm run dev --prefix web` in a second terminal. The editor proxy expects the Python server on port 3000. To test unattended drafting, start the Python service with `STUDIO_ENABLED=yes`. Enable the read-only /studio dashboard by setting STUDIO_PASSWORD to a long random value in the service environment. Sign in as studio. Never use real credentials or customer data in tests.

[Operations and live checks](docs/OPERATIONS.md) cover deployment, consent, provider access, evidence, monitoring and shutdown. [Pilot measurement](docs/PILOT.md) describes costs, attribution and decision criteria.

[Restaurant invitations](docs/RESTAURANTS.md) describe one-call authorization and withdrawal. [Studio production](docs/STUDIO.md) explains the creative library, synthetic narration, data limits and quality checks. The cloud setup script needs no live account credentials. To check the installed service without sending calls or publishing content, run `python -m ops.readiness`. Add `--remote` for HTTPS and owned line lookups once the actual host and phone credentials are in place.

The private Studio dashboard exposes an evidence download with timestamped samples and next-batch choices. Use `python -m studio.export --out /tmp/tablecall-review` for an editorial review folder with the rendered clips, covers and English caption files. Choose a new directory each time.

### Boundaries

- Search does not query a third-party API. The service can call only operator-approved locations and read only approved menu terms or the whole-kitchen script. A diner must approve the exact question list.
- The call worker identifies itself as automated. It asks for permission by keypad before speech capture, transcribes replies and asks staff to confirm each readback. No affirmative readback means no quote. Never interpret a transcript as medical clearance.
- The Studio reads only its editorial library, aggregate counters and provider statistics. It cannot use private call records as content. The three files from a local draft are not public Reels.
- Tests use test-only 555 lines, signed fixtures and isolated metrics. No suite proves the sound of a real phone call, Instagram permissions or live delivery.
