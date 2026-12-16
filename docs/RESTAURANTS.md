# One call with a willing restaurant

The directory records only historical names and locations. Ask an authorized representative through the restaurant’s published business channel. A guest selecting a place never authorizes an unsolicited automated call.

## Initial invitation

Verify that the official website, address and business line agree. Find the right contact for the location and offer quiet times outside service rushes. Never send a diner's identity or a real order in the invitation. Don't add anyone to a mailing list. Stop at a decline.

> Hello, we’re testing Tablecall, a service that helps diners ask restaurants about food allergies before they order. Would someone at your location be willing to take one short, clearly identified automated call at a quiet time you choose? The assistant asks up to four questions, asks permission before transcribing, and reads the answers back for confirmation. The diner sees confirmed wording for seven days. Staff can skip any question or decline the call. There’s no fee and no request to certify a meal. If this sounds useful, please let us know which business line and times would work.

The service can prepare a private invitation once a trusted contact channel exists. No command below sends mail, publishes restaurant replies or initiates a call.

## Issue and verify one invitation

Run these commands on the private host. Use a secure terminal and avoid shell history containing a contact, invitation link or permission reference. Set PUBLIC_ORIGIN to the production HTTPS origin if the host does not provide RENDER_EXTERNAL_URL. Source must be a public, canonical HTTPS page for the business. Use the directory ID from `python -m tablecall.ops list`. Offer one to five future Pacific times in YYYY-MM-DDTHH:MM format. Each window is 30 minutes, within 09:00–20:00, on the current day or next six days. Omit the dishes argument for whole-kitchen only.

```sh
python -m tablecall.ops invite --place "$PLACE_ID" --number "$LOCAL_BUSINESS_LINE" \
  --source "$BUSINESS_HTTPS_PAGE" --slots "$FIRST_START" "$SECOND_START" \
  --dishes "$VERIFIED_MENU_ITEM" --verified-business-contact
python -m tablecall.ops invitations
```

Only share the resulting private link with the verified representative. Anyone with the link can submit an acceptance, decline or withdraw. The fragment is stripped from the URL when the page opens. Reopen the original private link to change or check the response. Never put the link, email, personal name, phone number or evidence in a public issue, chat log or the repository.

**Acceptance cannot turn on calls.** Check that the same business authorized the chosen number and time through a separate verified channel. Review support for this type of call and consent with the provider. Store a non-personal reference to the business permission outside the app. Never process a private staff mobile number as a restaurant line.

```sh
python -m tablecall.ops activate --identifier "$INVITE_ID" --permission "$PERMISSION_REFERENCE" --verified-business-consent
python -m tablecall.ops audit
```

The slot becomes visible only when it is within 24 hours and the call service has budget. The diner still has to review and approve the exact questions. The worker checks the granted window again before placing a call. A single attempt exhausts that slot. No answer means no redial. Invitations expire at the end of the accepted window or the end of the last offered window if unanswered. The encrypted invitation is deleted seven days after expiry. The business permission reference and opt-out data are kept separately.

Permission covers the named business, permit, address, neighborhood, phone number and evidence source. Check the official name and the directory display name when refreshing a listing. Changing one of these identity fields suspends calling until a fresh verification. Recheck legacy approvals without a complete identity record. A new inspection date alone leaves consent intact. Old receipts keep the location shown when the diner submitted the request.

The diner may choose up to four topics, including current package warnings and supplier labels. Ask the intended respondent to have those sources to hand if available. The assistant can repeat the approved allergy or dish, explain cross-contact and identify itself. It will not give out personal details, guess the severity of a reaction or suggest what a diner can eat. After a clarification during confirmation, the assistant reads back the full answer again. Unresolved questions stay open.

## Decline, withdrawal and support

A representative can decline or withdraw from the private link. This removes availability and cancels queued calls. A call already dialing may still ring. The staff member can hang up, or press 9 to stop future calls. An operator can use `python -m tablecall.ops stop "$PLACE_ID"` and check Twilio for an attempt already in progress. Do not re-contact opted-out locations. If a wrong destination or another incident is reported, turn calling off, suspend that partner and reconcile the event privately.

Withdrawal discards the unfinished conversation in the local store, including any earlier readbacks from the same active call. It cannot recall wording that was already delivered, or remove provider records. For deletion requests, check both the service and the provider.

Any handoff to another staff member needs their own consent. On a detected handoff before the first answer, the assistant pauses, repeats its disclosure and waits for a fresh keypad opt-in. On a later handoff it ends the interaction to avoid mixing two people’s replies. Undetected transfers are a residual risk. Ask the intended respondent to take the call directly.

## What a real pilot must establish

Check the private call record against the provider account, business line, agreed window, speech consent, question list, staff role, readback times, unresolved details and first result-open time. Request permission for any additional evidence. A provider record cannot establish what the kitchen actually does. Ask the willing partner to review the wording for accuracy. Stop and investigate every material transcription error before expanding.

Call reference matching uses the last ten characters only as a human lookup aid. Reconciliation uses the full ID and compares caller, destination and account. A provider-checked opened reply requires a completed call, positive duration, staff opt-in, at least one confirmed readback and a first display. This can still be a partial result. Missing prices remain unpriced until billing information is available.

## A staff member needs to withdraw a reply

A report of incorrect wording or a changed recipe needs prompt human review. Check the person’s authority on the independently verified business channel. Use the agreed time, business line, location and full provider call record to identify the affected interaction. Don’t rely on a short reference alone. Suspend the partner for an incident.

After verification, an operator on the private service can withdraw a single retained reply. This is irreversible. The command asks for the **full** call ID in a private prompt. Never send it in chat or include it on a command line.

~~~sh
python -m tablecall.ops withdraw-reply --place "$PLACE_ID" --verified-business-request
~~~

The command removes the stored answers, role and rating from the active receipt, keeps the original questions and flags a new notice in My requests. It cannot write new staff wording. The diner can acknowledge or delete the notice. A late call record, view or rating cannot restore the prior response. The original seven-day deadline stays in place.

This is separate from stopping future calls. There is no email, text or push alert. A diner using the app sees the notice on a successful refresh. The app hides confirmed replies on detected connection loss. Previously read wording, screenshots and service-provider records cannot be recalled. Check what the diner can see and use any separately authorized incident channel. Always confirm with staff when ordering.
