# Creative operations

Tablecall Studio makes short, illustrated question guides. They do not feature diners, staff or customer testimonials. It uses an editorial library of 27 foods, four distinct question pairs per food, and four opening styles. Each pair covers a different allergy for that dish. It pairs one product walkthrough with two different treatments each day. A photo-led explainer, a printed ticket, an illustrated place setting and an animated pantry tin rotate through those positions. The tin reveals an ingredient to ask about. It makes no claim about a recipe. The food illustrations are generated. Product images come from a clean browser session using the real question builder. No staff replies or diner records are used as creative inputs.

## Daily production

Each Pacific day gets three slots. The planner avoids the last seven days of subjects, favors new wording and layouts, and records the evidence behind any change. It can retest the two openings with the largest observed gap in different formats and try a different closing line in the remaining slot. Each script uses six three-second scenes. The score is synthesized from the campaign identifier and visual treatment. A local collection of 764 synthetic narration cues, generated in advance, keeps the daily worker small. Daily renders need no model download or paid voiceover service.

On a fresh volume the calendar rotates 108 kitchen question pairs over the first 36 days. Food images can return on day 10 with new questions. The 432 openings depend on the available pair and approach. Use `python -m ops.check_calendar` for a 180-day planning check with no publishing or analytics. This is a forecast only. A check of opening variety does not measure repeat viewing, comprehension or demand. Refresh scripts when wording starts repeating, a product screen changes, or actual aggregate results suggest an unmet need. Keep contact details, medical histories and private quotes out of all art, copy and prompts. A diner’s consent to a call never includes permission to use it for marketing.

Use `python -m studio draft` to render today on a test volume. Use `python -m studio report` for the available evidence. Neither command publishes. Avoid generating future days on a live volume as plans are committed at creation and would miss later evidence. See [operations](OPERATIONS.md) for account, switches, service, verification and recovery.

## Quality checks

- `python -m ops.check_art` samples title and caption margins across every current combination of story, hook and treatment. Check actual playback and the Instagram crop separately. This test cannot assess audience response.
- Each film is decoded from start to finish. The encoder checks 540 frames of 1080 × 1920 H.264, 30 fps, 18 seconds and 48 kHz stereo AAC. It measures integrated loudness and true peak after compression, rejects outliers and saves the final SHA-256 digest before allowing publication.
- `python -m ops.check_container --image tablecall:local` runs an isolated local Docker instance with calls and publishing disabled. It verifies the consumer bootstrap, secure cookie, private Studio, three distinct files, missing-data semantics and byte-identical movies after restart. The temporary volume is removed at the end. Local memory samples are not production capacity guarantees.
- After updating the UI, build it, then run `python -m studio.capture` from an isolated development environment with no live credentials. This regenerates the tap locations and cropped screenshots. Check the actual montage and update all scripts that reference changed controls.

## Updating narration

The daily container needs only the checked-in audio, cue index, artwork and fonts. New copy requires a one-time editorial rebuild. The script in ops/narrator.py uses [Kokoro v1.0](https://github.com/thewh1teagle/kokoro-onnx/releases/tag/model-files-v1.1) with the synthetic af_heart voice. The [upstream license notes](https://github.com/thewh1teagle/kokoro-onnx#license) list the model under Apache 2.0 and the runtime wrapper under MIT. Neither model weights nor speaker embeddings are distributed here. Keep the model and temporary cache outside the repo.

Download kokoro-v1.0.onnx and voices-v1.0.bin from the release into a private working directory. The script verifies the published SHA-256 digests before inference. Use the development environment and an optional separate set of packages.

```sh
uv run --frozen --with kokoro-onnx==0.5.0 --with onnxruntime==1.32.0 python -m ops.narrator "$MODEL_DIRECTORY"
python -m ops.check_art
pytest -q tests/test_studio.py
```

Review the changed lines by listening to the mix, especially food names, negatives and unfamiliar words. The script rejects overlong cues. It never trains on an individual or synthesizes real restaurant answers. Voiceover is disclosed in the captions. Confirm current platform labeling, music and disclosure rules in the actual professional account before launch.

## Checking the whole rotation

Run the following with the production image on Linux. Use a fresh disposable container with no mounts or secret values. The check refuses an existing data directory and requires isolated networking. It uses a single logical CPU and a fixed test calendar. The default produces nine batches. The full check below produces 36 batches and requires 108 unique scripts. It validates each movie and probes the local health and directory endpoints during production.

~~~sh
docker run --rm --network none -e CALLS_ENABLED=no -e PUBLISH_ENABLED=no -e STUDIO_ENABLED=no tablecall:local python -m ops.check_rotation --full-library > rotation.json
~~~

This check measures rendering and serving together. Health and latency numbers belong to the test machine. RSS is a sample of process memory that can double-count shared pages or miss spikes. Verify the memory limit on the intended host. Daily scheduling, publishing, user activity, speech and Instagram Insights each need their own verification.

## Reading the evidence

A public link requires a media ID, Reel type, matching account and caption code. Signed-out playback is verified separately. A visible view count is not first-party attribution. The /ig page offers recent published titles or manual code entry and a prominent skip button. Count card opens, completed clipboard writes and share-sheet actions as product use signals. A share action cannot prove delivery or consumption by its recipient. No ad identifiers, health details, staff replies or contact matching are sent to Instagram.

Studio keeps the latest totals and also saves aggregate outcomes with each platform observation. It compares the first qualifying samples in the 4–8 and 24–32 hour windows. The dashboard explains dropped steps as hypotheses. It can flag few call offers despite many previews, few confirmed replies despite accepted requests, or few attributed visits despite reach. Review ongoing requests and tracking coverage first. It suggests changing only the third clip’s closing line when testing a problem such as limited call coverage. A result with at least one confirmed readback can be inconclusive. A complete opened result has acknowledged wording for all questions, a reported role, no flagged uncertainty and an observed first display. Even then, the wording could be incomplete or wrong.

## Private review and evidence

After rendering a day, run `python -m studio.export --day YYYY-MM-DD --out "$NEW_REVIEW_FOLDER"` on the service volume. Choose a new path outside the public directory. This validates three unique checksums, decodes every frame and packages the clips, covers at one second, English WebVTT cues, captions, rationales and technical properties. Use same-day output for publication. Treat an uncertain provider outcome as unresolved.

When a viewer voluntarily enters a published code, the service can offer a matching example. It does not apply allergies without a second action. Unpublished plans and mismatched copy never become a suggested form. A selected example is editable and still subject to restaurant permission and the exact menu list.

The illustrated edition includes original line drawings for both questions in each story. It keeps real screenshots and treats food as editorial illustration. The 18-second narration comes from the approved cue library. Uploaded videos already include visible question text. The WebVTT files are separate review aids.

Use the protected /studio page for per-post outcomes and opening-style comparisons. The measures download or `python -m studio evidence` includes observation times, raw platform values, aggregate events by UTC day and the prior media codes behind each decision. Null means unavailable. The counts of posts and Insights samples describe the local ledger. They do not measure reach. The skip rate is shown in raw platform units until the account’s API definition has been verified. Keep this operator report private.

Use the separate public links export for signed-out checks. Never transfer a database or account token to a review machine. Empty link exports fail verification. Missing or failed checks cannot be counted as public playback. See [Operations](OPERATIONS.md) for the command and evidence requirements.
