# Tablecall

An allergy-question builder for San Francisco diners. The public project guide helps you prepare specific questions for staff and copy them on your device. It does not place calls or report allergy safety. Always discuss your allergy directly with the kitchen before ordering.

## Project guide

Use Python 3.12, uv, Node 24 and npm. From the repository root, run

```sh
uv sync --frozen
npm ci --prefix web
. .venv/bin/activate
ops/build-guide.sh
pytest -q tests/test_guide.py
```

The tests require Chromium. Set CHROMIUM to its executable if it isn't /usr/bin/chromium. The generated web/guide directory is for the /tablecall/ path and contains no server credentials, call history or restaurant numbers. The guide is a separate build from the phone service. Favorites stay in browser storage. Choices are processed on device in the guide.

## Directory provenance

There are 25 listings each for Mission, North Beach, Inner Sunset and Marina. The directory cross-references name, street address, neighborhood, permit and date in [San Francisco DPH food inspections](https://data.sf.gov/d/tvy3-wexg) using a [September 22, 2026 extract](https://github.com/dbrown540/nb-food/blob/8f5408a35b30a6847399ec25e54e36f30dc68ed8/data/inspections/current/inspections_2024_present.meta.json). Cuisine and display names are editorial. Food imagery is AI-generated illustration. It does not depict the listed restaurants’ dishes.

This source establishes a historical listing only. It cannot establish current business status, menu, willingness to take calls or allergy practices. No inspection rating is used or presented. Reproduce the historical matching check with

```sh
gh api -H 'Accept: application/vnd.github.raw+json' 'repos/dbrown540/nb-food/contents/data/inspections/current/inspections_2024_present.csv?ref=8f5408a35b30a6847399ec25e54e36f30dc68ed8' > /tmp/tablecall-dph.csv
.venv/bin/python -m ops.match_directory /tmp/tablecall-dph.csv
```

DM Sans and Fraunces are distributed under the SIL Open Font License. See web/public/licenses for notices.
