# Wedding Beats song requests

The GitHub Pages site links to `/requests/`, which opens the creation and management app at `requests.weddingbeats.ca`. The AWS distribution serves that app and one public subdomain per wedding. Only the files under `web/` belong in the distribution's static bucket. Do not upload the offline preview.

## Access

Guests can browse and submit song requests without signing in. Owners can reopen the editor at `https://requests.weddingbeats.ca/#manage`. They enter the original email address, follow a single-use link and select their wedding. A new slug is allocated by a conditional write only after email confirmation. Entering a competing claim cannot replace an existing page.

The separate staff form at `https://requests.weddingbeats.ca/#dj` sends only to the designated DJ inbox. The directory shows today and upcoming dates in ascending order, followed by retained past weddings in reverse order. Played status and manual ordering persist in the shared queue. Requests arriving during an edit stay on the list. A conflicting DJ edit triggers a refresh. The dashboard polls every ten seconds while visible.

Magic links expire after 15 minutes. The browser removes the fragment before exchanging it. A token can be consumed once. Store only the session in sessionStorage on the control subdomain. Sessions expire after 12 hours. The DJ and owner roles are separate, even if a staff member owns a page. Never log tokens, recipient addresses, request bodies or authorization headers.

## Scheduled events

All dates use America/Vancouver. EventBridge checks every five minutes. On or after 18:00, send at most one daily digest if visible guest requests have arrived since the previous summary. At 10:00 on the following day, send the owner the wedding keepsake even if they disabled daily summaries. The attachment includes all visible stories. When no songs were requested it has room to write memories. The congratulatory message includes the exact deletion day. The digest cursor advances past the material in the keepsake.

Access ends at the start of the date two calendar months after the wedding. Shorter months use their last day. The worker explicitly deletes expired pages, as does a read of an expired page. DynamoDB TTL provides secondary cleanup. No PDF copies are stored. Deleting the page cannot revoke already delivered mail. Tokens and sessions have separate short lifetimes.

## Build and release

1. Run `python3 package.py` from this directory with Python 3.12 or later and Node. Tests use an isolated store, synthetic guests and captured mail. The optional pypdf module adds a text extraction check. The Lambda runs Python 3.13 using its own boto3 SDK.
2. Confirm the public hosted zone against the registered nameservers. Check for existing wildcard records and other active service names. Preserve MX, existing DKIM, apex and www records. Obtain an ACM certificate for `*.weddingbeats.ca` in us-east-1 with DNS validation. Verify the domain in SES in ca-central-1 with its supplied DKIM CNAME records. Confirm production sending access.
3. Upload the immutable Lambda ZIP to a private bucket in ca-central-1 using the printed object key. Deploy `infra/requests.yaml` with CAPABILITY_IAM, CodeBucket, CodeKey, random URL-safe OriginGuard of at least 32 characters, and PublishDNS false. Keep OriginGuard out of logs and source control. Reuse the previous parameter on updates. This creates a separate stack without altering the enquiry service.
4. Upload the contents of `web/` to SiteBucket preserving paths and MIME types, with index.html last. Check the distribution shell, the public availability endpoint, rejection of anonymous directory requests, and direct API rejection. Confirm the sender and certificate before activating DNS.
5. Set PublishDNS true with CertificateArn and HostedZoneId to attach the certificate, DNS and schedule. Confirm links, actual owner and staff delivery, and a test page with an authorized inbox before merging the GitHub Pages entry points. Keep the asset deployment and code in sync on subsequent releases.
6. Roll back using the preceding immutable code key and asset versions. Setting PublishDNS false removes the wildcard and disables scheduled work. Existing pages remain in the retained table, with DynamoDB TTL still active.

## Operational limits

This version is intended for a modest wedding calendar. A page and all its entries share one conditional-write item. It rejects new additions beyond 373,000 UTF-8 bytes before reaching DynamoDB's size limit. The directory and scheduler scan the paginated table. For higher volume, split entries into separate items, index due work and shard delivery. Conditional leases prevent simultaneous workers sending the same event. As with other email services, an ambiguous timeout after acceptance can result in a duplicate on retry. Monitor delivery errors and bounced addresses. All public text is escaped. Use the private owner controls to remove unwanted requests.

## Keepsake design

The host download and the day-after email both use `backend/keepsake.py`. The generated PDF embeds each print font and the 1983 × 793 vinyl and rings cover once. Each page has a clickable weddingbeats.ca header. Keep the fonts, their OFL licences, cover and metrics together in `backend/print/`. The build packages these assets for offline rendering in Lambda. After replacing a font, install fontTools locally and run `python3 font_metrics.py` before rebuilding. Production requires no font tooling.

The web app uses the typography and photo from the existing Wedding Beats site. The QR encoder includes its licence in qr.js.
