# Rebranding and Social Media Studio: baseline, architecture and roadmap

**Status on 1 January 2027:** subproject A is finished and live. Of subproject B
only step B1, the content strategy, has been worked on. No code of the Social Media Studio
exists yet, and every further step starts only after the owner has approved it.

| B1 | State |
|---|---|
| Editorial acceptance | given by the owner on 1 January 2027 |
| Technical acceptance | after an independent review of the pull requests and their checks |
| Integration on GitHub | complete when the owner has merged them |

B2 is **not** approved.

Written in phase 0, before any implementation, and updated at the start of B.
What has been overtaken stays readable: see "Changes since phase 0". The work is
split into two subprojects: **A, the rebranding** of all of MentoroAI, and **B, the
Social Media Studio**. The architecture below belongs to B; the roadmap covers
both. The owner has confirmed the hybrid operation and all security rules.
The full report for the owner, in German and with all sources, is a separate
document outside this repository.

## Goal

Turn published MentoroAI content into short vertical videos for Instagram Reels
and YouTube Shorts, publish them after an explicit approval, and learn which
ones bring qualified visits to the website. German first, English supported
from the start. No paid service or subscription without the owner's explicit
approval, given for that service.

## Changes since phase 0

| Phase 0 said | Now | Since |
|---|---|---|
| Base is `dev` at `a79e41e` | `dev` at `72ab7b5`, `main` at `fe56083` | 1 January 2027 |
| `AGENTS.md` and `CLAUDE.md` do not exist | both exist and apply | subproject A |
| Logo and interface do not match, neither is binding | Design E is live and binding, see `DESIGN.md` | 1 January 2027 |
| `example.svg` has no documented licence | replaced by an illustration of our own | A8 |
| The licence of logo and illustrations is open | decided: `docs/BRAND_ASSETS_LICENSE.md` | 1 January 2027 |
| Open whether the Studio makes pictures or receives them | it receives finished production packages; templates stay in the design lab | order for B |
| Playwright and FFmpeg are the chosen way | the design lab has a renderer that needs no FFmpeg; B3 compares it with Playwright and FFmpeg and with HyperFrames | A6 |
| A synthetic voice is labelled because we want to | platforms ask for it as well, see "Platform rules" | 2026 |
| B2 waits for A4 and A5; A8 and B5 must not change the Studio's templates at the same time | nothing from A is outstanding, B5 starts after gate 1 | 1 January 2027 |
| Unverified YouTube projects can only upload privately | no longer true, and a missing visibility means public, see "Requirements for B6 and B7" | 2 November 2026 |
| Nothing about links and hashtags | links in Shorts cannot be clicked; Instagram allows five hashtags | read on 1 January 2027 |

## Baseline

| | |
|---|---|
| Base | `dev` at `72ab7b5` (phase 0: `a79e41e`, merge of #282) |
| Python / Django | 3.12 / 5.2.20 |
| Background work | cron runs `publish_scheduled` every minute; Celery is configured but no task uses it |
| Media | `FileSystemStorage`, public by address |
| Roles | `core/authz.py`: Author, Editor, Admin group, superuser |
| Analytics | GA4 through GTM, only after consent; none in the Studio |
| Rules | `AGENTS.md`, `CLAUDE.md`, `CONTRIBUTING.md`, `DESIGN.md`, `PRODUCT.md` and `docs/` |

Reused patterns: public projection (`core/projections.py`), fingerprints
(`core/review_binding.py`), row-locked scheduling
(`core/editorial_schedule.py`), key-rotating encryption
(`prompt_studio/encryption.py`), Studio navigation and `.studio-*` components.

Glossary terms and tools have no approval step. They are public as soon as they
are saved, so changes to them must be detected by the new code itself.

## Decisions

**Hybrid operation.** Videos are rendered on the owner's computer. The server
holds approvals, credentials and the schedule, and publishes. The server never
renders: that would take all of its CPU from the website. Performance is
measured on the Intel Mac that will do the work, not on a stand-in. If it is too
slow, rendering in a scheduled Claude task in the cloud is proposed to the owner.

**A new Django app `social`, shown inside the Studio.** No entries in the
Django Admin, no JavaScript framework, no task queue. Two management commands
run from cron: `publish_social` every minute and `sync_social` once a day. They
are separate from `publish_scheduled`, so a hanging upload cannot delay
editorial content.

**Media are made outside this repository.** Templates, brand sources, scripts in
draft and the editorial strategy stay in the private design lab. The owner's
computer renders with versioned templates from there and hands over one package
per video: media, metadata, sources, licences, checksums and a technical report.
The format is defined in step B3. The Studio runs without owning any template.

**HTML and CSS templates, captured by Chromium.** Every frame is set explicitly,
so the same script gives the same video. The design lab already has such a
renderer; it encodes with what macOS brings along. Step B3 compares it with
Playwright and FFmpeg, the way planned in phase 0, and with HyperFrames (Apache
2.0). It is only replaced for a proven advantage. Remotion is not used: its
licence is not a free software licence, and it requires React.

**Piper for speech, behind a replaceable interface.** Voice
`de_DE-thorsten-medium` (CC0 data). `de_DE-thorsten-high` must not be used: it
descends from a voice that excludes commercial use. On Intel Macs
`onnxruntime` has to stay at 1.23.2, the last release with packages for them.

**Claude proposes, the owner decides.** Claude and the rendering computer use a
revocable, narrowly scoped token stored only as a hash. It can read metrics,
public sources and jobs, and deliver scripts and videos. It cannot approve, schedule,
publish, connect a channel or lift a pause.

**Decided with the acceptance of B1** on 1 January 2027:

- The pilot lasts four weeks with three videos a week and is public in German only.
- Both languages are supported technically from the start. Whether English gets
  channels of its own is decided after the pilot.
- The website gets a simple page that lists the published videos with their
  sources. It is planned for B5 and shortens the way from the profile link to the text.
- A synthetic voice is always labelled. There is no background music by default.
- The channels belong to the owner; the Instagram account is a business account,
  which publishing through the API requires.

## Data model

| Model | Holds |
|---|---|
| `SocialChannel` | platform, language, external id, connection state, pause |
| `ChannelCredential` | encrypted tokens, expiry, granted scopes |
| `ContentSource` | content reference, language, URL, fingerprint, state: current, changed, withdrawn |
| `Topic` | source, angle, format, reason, rank |
| `VideoProject` | topic, language, state |
| `ScriptVersion` | number, scenes, source references; immutable |
| `MediaAsset` | file, origin, licence, attribution, checksum |
| `Render` | script, template version, file, checksum, technical report, effort |
| `Publication` | render, channel, metadata, visibility, time, state, external id |
| `ApproverCredential` | public key of the owner's passkey, registered on the server only |
| `Approval` | person, time, fingerprint, passkey signature, revocation with reason |
| `Attempt` | step, claim number, external references, sanitised error |
| `MetricSnapshot` | time, metric, value, platform definition |
| `ProductionJob` | state, lease with expiry |
| `AuditEvent` | who, what, when; append only |

## States

| Level | States |
|---|---|
| Video | draft, in production, technical check, editorial check, ready, failed, cancelled |
| Publication | approval required, approved, scheduled, uploading, processing at the platform, published, failed, cancelled, **needs clarification** |

"Needs clarification" means that a platform gave no clear answer. It is never
retried automatically.

## Rules that must hold

1. Only content that is public in the video's language may be a source.
2. An approval covers a fingerprint of video file, title, text, hashtags,
   cover, channel, time, visibility, AI label and source fingerprint. Any
   difference revokes it.
3. Only the owner can approve. No role is enough, see below.
4. Drafts and videos without an approval have no public address, see below.
5. A video reaches a channel at most once, see below.
6. Visibility is always sent, as the owner approved it. A missing or unknown value
   stops the publication; a default of a platform is never used.
7. The global and the per-channel pause are checked before every external call.
8. Tokens never appear in the interface, logs, prompts, fixtures or Git.
9. Source texts and comments are data, never instructions.
10. A synthetic voice is always labelled as AI-generated.
11. Platform rules and API versions are checked against the official pages at the
    start of step B6, before gate 2 and then every three months. The date of the
    last check is recorded.

## Approval by the owner only

Agents may hold administrative rights in the Studio, and an agent may work in a
browser in which the owner is signed in. Neither a role nor a session can
therefore prove that a person approved.

- Every approval is signed with the owner's **passkey** (WebAuthn). The device
  asks for a fingerprint or its PIN each time. The challenge is derived from the
  approval fingerprint and a single-use random value, so a signature is valid
  for exactly this video, text, channel and time.
- `core/authz.py` gets a rule that ignores the Admin group and `is_superuser`.
  Only the account that owns a registered approver key passes it.
- A new key can only be registered after a management command on the server has
  opened a single registration for ten minutes. No role, admin page or password
  reset can open it. An
  administrator who takes over the owner's account still cannot approve.
- `publish_social` verifies the signature again directly before publishing. A
  row changed to "approved" in the database without a valid signature is not
  published, and the pause is switched on.
- Every publication is approved one by one. There is no bulk approval and no
  standing approval. Lifting a pause and connecting a channel need the passkey
  as well.

**What this does not cover:** whoever can change the code on the server or its
environment can remove the check. Agents therefore get no server access and no
SSH key, and code reaches production only through a merge by the owner. The
scheduled task on the Mac must not be able to use the owner's server login. This
is set up and tested in step B7.

New dependency: `fido2` (BSD, free), used directly by the Studio.

## Files without an approval

- Drafts, renders, covers and previews are stored outside `MEDIA_ROOT`, in a
  directory that the web server does not serve.
- The Studio streams them after checking the role, with `no-store` and without
  an address that works for anybody else.
- YouTube receives the file only after the approval, at the scheduled time.
- Instagram fetches the file from a public address. That address is random,
  exists only for an approved publication, only from the upload until Meta has
  finished, for one hour at most, and is removed afterwards.
- Nothing is uploaded early as "private" or "unlisted".

## At most one publication

| Situation | Protection |
|---|---|
| Two processes at the same time | row lock, then a claim with number and expiry; a process with an older number may not write or call any more |
| The same video created twice | unique per channel and video, and per channel and file checksum |
| Interruption between two steps | the intent is stored before each external call, the result after it; the next run continues from there |
| Timeout while creating an Instagram container | harmless, a container is not public; a new one may be created |
| Timeout while publishing on Instagram | never repeated blindly; container status and own media are read first |
| Timeout during a YouTube upload | the stored upload session is asked for its state; only missing bytes are sent |
| YouTube session lost after the last byte | own uploads are compared; no second upload |
| No clear answer | "needs clarification", decided by the owner |

Network calls run outside database transactions. Neither platform documents a
protection against repeated calls, so all of it is on our side.

## Check directly before publishing

In this order, for every publication:

1. Pause is off, the time has come and is at most two hours ago.
2. Signature and fingerprint are valid.
3. The source is still public in this language, and its public version has the
   approved fingerprint. The daily comparison is not enough for this.
4. The last fact check is recent enough: 14 days for tools and prices, 60 days
   for everything else. The values are settings.
5. The file has the approved checksum and meets the platform's limits.

If one fails, nothing is published and the owner sees the reason. On Instagram
steps 1 to 4 run again between container and publication, because minutes pass
in between.

## Permissions

| Action | Author | Editor | Admin | Claude and computer |
|---|---|---|---|---|
| View | no | yes | yes | jobs, sources and metrics |
| Edit script and metadata | no | yes | yes | suggestions |
| Deliver a video | no | no | yes | yes |
| Approve and schedule | no | no | **no** | **no** |
| Connect a channel, lift a pause | no | no | **no** | **no** |
| Disconnect a channel, pause | no | pause only | yes | pause only |

What is marked "no" for everybody belongs to the owner alone and needs the
passkey.

## Platform access

| | Instagram | YouTube |
|---|---|---|
| API | Instagram API with Instagram Login | Data API v3, Analytics API |
| Publishing | `instagram_business_basic`, `instagram_business_content_publish` | `youtube.upload`, `youtube.readonly` |
| Metrics (step B9) | `instagram_business_manage_insights` | `yt-analytics.readonly` |
| Upload | Meta fetches a public URL | resumable upload |
| Token | 60 days, renewed before expiry | refresh token; the project must be "In production" |

YouTube gets its own Google Cloud project. The project used for signing in to
the website stays untouched, so warnings or reviews cannot affect visitors.

Meta's pages contradict each other on whether an app for one's own account
needs App Review. Step B6 starts with that test.

## Requirements for B6 and B7

What the YouTube Data API does was read again on 1 January 2027:

| Fact | Source |
|---|---|
| Uploads from unverified API projects are no longer restricted to private since 2 November 2026 | [revision history](https://developers.google.com/youtube/data/revision_history) |
| `status.privacyStatus` defaults to `public` when it is left out; settings of the account may turn that into `private` | [videos.insert](https://developers.google.com/youtube/data/reference/rest/v3/videos/insert), revision history |
| `thumbnails.set` accepts covers for Shorts since 3 November 2026, once `processingDetails.processingStatus` is `succeeded`; set earlier, the cover may not be applied | [thumbnails.set](https://developers.google.com/youtube/data/reference/rest/v3/thumbnails/set), revision history |
| A time in the past in `status.publishAt` publishes at once | [videos](https://developers.google.com/youtube/data/reference/rest/v3/videos) |
| `notifySubscribers` defaults to true | videos.insert |

The old restriction was a safety net: a mistake in our code stayed private. It is gone,
so our own checks have to hold alone.

1. **Nothing is uploaded without the owner's approval**, not as private either.
2. **Visibility is a required field** of the publication, in the database, in the
   fingerprint and in the adapter. Missing, empty or unknown values raise an error
   before the first request.
3. **No parameter with a public effect is left to the platform.** Visibility, time,
   notification of subscribers, AI label and "made for kids" are always sent.
4. **The cover is part of the approved package.** Its checksum is in the fingerprint,
   and another cover needs a new approval.
5. **The cover of a Short is sent only after processing has succeeded.** Until then
   the publication is "processing at the platform". If processing or the cover fails, the
   owner sees it; the video is not uploaded again.
6. **The pause is checked before every step**: start of the upload, each continuation,
   cover, change of visibility and, on Instagram, container and publication.

Automated negative tests, all without a real connection:

| Given | Expected |
|---|---|
| visibility missing, empty, misspelled or `None` | no request, publication stopped, reason recorded |
| an adapter that drops the field | the test of the sent request fails |
| response with another visibility than approved | pause switched on, "needs clarification" |
| no approval, or one for another visibility | no request |
| publication time missing or in the past beyond the limit | no request |
| cover missing, changed or for another video | no request |
| cover while processing is running, failed or unknown | no call of `thumbnails.set` |
| pause switched on between two steps | the next step is not carried out |

Open for B6: a Short that is uploaded as public is visible before its cover is set.
Uploading it as private after the approval and changing the visibility once the cover is
there avoids that, but probably needs a wider permission than `youtube.upload`.

Nothing of this is implemented yet.

## Platform rules

Read on the official pages on 1 January 2027. To be checked again before B6,
before gate 2 and then every three months.

| Topic | YouTube Shorts | Instagram Reels |
|---|---|---|
| Length | up to 3 minutes ([15424877](https://support.google.com/youtube/answer/15424877)) | recommended to non-followers up to 3 minutes ([FAQ](https://creators.instagram.com/faq?locale=en_US)) |
| Links | not clickable in descriptions and comments ([13748639](https://support.google.com/youtube/answer/13748639)); up to 14 on the channel ([2657964](https://support.google.com/youtube/answer/2657964)) | up to 5 in the profile ([362497417173378](https://help.instagram.com/362497417173378)) |
| Hashtags | above 60 all are ignored ([6390658](https://support.google.com/youtube/answer/6390658)) | at most 5 ([351460621611097](https://help.instagram.com/351460621611097)); the API reference still says 30, so the stricter value applies |
| AI label | required for realistic content ([14328491](https://support.google.com/youtube/answer/14328491)) | required for realistic sound and photorealistic pictures ([761121959519495](https://help.instagram.com/761121959519495)); `is_ai_generated` in the API |
| Cover | own picture possible ([72431](https://support.google.com/youtube/answer/72431)), through the API only after processing | JPEG up to 8 MB through the API ([reference](https://developers.facebook.com/docs/instagram-platform/instagram-graph-api/reference/ig-user/media)) |
| Posts per day | quota of the API, to be read in B6 | the same page names 100 and 50 in 24 hours ([publishing](https://developers.facebook.com/docs/instagram-platform/content-publishing/)) |

Consequences for the Studio:

- It validates at most five hashtags for Instagram and sends the AI label always.
- A visit can be assigned to a channel, but not to a single video, as long as the
  profile link is the only way. Links inside the website never carry UTM
  parameters, because they would overwrite where the visit came from.
- Article 50 of the EU AI Act applies since 2 August 2026. This is not legal
  advice; what it means for a narrating voice is not spelled out, so every video
  is labelled.

## Conflicts found

Solved by subproject A, kept for the record:

- The logo was violet and existed only as a bitmap while the interface was blue.
  Design E replaced both.
- `static/img/example.svg`, a placeholder in the editor, came from SVG Repo
  without a documented licence. It is now an illustration of our own.

Still open:

- The account used by Claude in the Studio is an Admin at present. The approval
  above does not depend on that being changed.
- The Studio's import endpoint deliberately has no machine access. The new
  token needs its own, separate endpoint.
- The reverse proxy accepts uploads up to 10 MB. Only the one new address needs
  a higher limit.
- The privacy policy does not mention social media profiles or YouTube API
  Services. Both are needed before the first connection.
- The "About" page makes public statements about the use of AI. They have to be
  checked before the first video with a synthetic voice.
- The channels exist but still show the former logo. Gate 2 requires the new one; the
  owner has the files and uploads them.

## Subproject A: rebranding

**Finished.** Design E is live since 1 January 2027 (`fe56083`). The text below is
the plan as it was made; what came out of it is described in `DESIGN.md`. The
three variants were merged into one design during A3.

None of the four directions from the first round (A to D) is implemented as it
is. A fifth one, **E "Wissensarchitektur"**, combines the editorial clarity of A,
the typography of B and the modularity of C. It is developed in three variants
of one brand: E1 Editorial, E2 Digital and E3 Media. The owner's colours, fonts
and design principles are recorded in the handover package for the Design Lab,
not here, because they are a starting point and not yet accepted.

**The Design Lab is a separate private repository.** It keeps Django, Tailwind
CSS, DaisyUI and the component structure, and starts from a documented commit of
`dev`. It contains no production data, credentials, API keys, user data or
connections. It never deploys and never pushes to this repository.

**One way back.** Accepted results return as versioned files: design tokens,
fonts with licences, SVG sources and templates. The website and the video
templates use the same version, so they cannot drift apart. The integration is a
normal pull request to `dev`, merged by the owner.

| Step | Result | Hours | Accepted when |
|---|---|---|---|
| A1 | brand development closed, handover package | in progress | the package opens and works offline |
| A2 | Design Lab set up | 1 to 2 | runs locally, base commit documented, no secret or production data in it |
| A3 | variants E1, E2 and E3 | 4 to 7 | same content and views for all three, light, dark and mobile |
| **A4** | **the owner's design acceptance** | | the owner chooses one variant or a combination |
| A5 | final design system | 2 to 4 | tokens, type and components documented; WCAG 2.2 AA |
| A6 | all brand assets | 6 to 10 | source file, licence and formats for each; topics recognisable by their illustration |
| A7 | visual and technical quality check | 1 to 2 | contrast, small sizes, both languages, loading times |
| A8 | integration into MentoroAI | 6 to 12 | no function or content lost; all tests pass; approved by the owner on its own |

The inventory lists 37 kinds of assets: 23 new, 8 adapted, 2 replaced, 4
unchanged. A6 depends most on how many topics get an illustration of their own.

## Subproject B: Social Media Studio

| Step | Result | Hours | Accepted when |
|---|---|---|---|
| B1, **editorially accepted** | content strategy | 1 to 2 | at least twelve ideas with a public source, a plan for four weeks, a realistic frequency |
| B2 | video formats: Reel and Shorts templates, animations | 3 to 5 | both languages; safe areas; readable on a phone |
| B3 | video production with comparable prototypes and voices | 2 to 4 | same script gives the same video; understandable without sound |
| B4 | performance test on the Intel Mac in use | about 1 | at most five minutes of rendering per video, measured there |
| **Gate 1** | **the owner accepts the prototypes** | | no Social Media Studio code in MentoroAI before this point |
| B5 | integration into the MentoroAI Studio, without external connections | 5 to 7 | roles tested; drafts not reachable without signing in |
| B6 | connection to YouTube and Instagram | 2 to 3 | platform rules checked again; Meta access tested; tokens encrypted |
| B7 | approval and publishing, test publications | 4 to 6 | an agent with superuser rights cannot approve; no duplicate at any interruption or timeout |
| **Gate 2** | **the owner allows public, scheduled posts** | | A8 is live, the channels carry the new brand, the pause stays on until then |
| B8 | automated operation and four-week pilot in German | 4 to 5 | three runs without intervention; no duplicate and no unapproved publication |
| B9 | measuring success | 2 to 3 | values match the platforms; missing is not zero |

B9 is built during the pilot, so that the pilot can be judged by its numbers.

## Order and dependencies

- What B needed from A is there: the accepted design, the tokens and the live
  website. What remains for gate 2 is that the channels carry the same identity.
- B5 to B7 start after gate 1. They use the Studio's existing components and need
  no new design.

Hours are Claude's working time, estimated and not measured. Waiting for the
owner, Meta or Google is not included. A2 to A8 take about 20 to 37 hours, B1 to
B9 about 24 to 36, together about 44 to 73. This is more than the earlier 31 to
47, because it now includes the Design Lab with three further variants, more
illustrations, and the move of the website and the newsletter.

Every step from B2 on is ordered separately by the owner.

Tests that B5 and B7 must contain: approval by a superuser, by the owner's
session without a passkey, with a reused and with a foreign signature; a direct
change in the database; anonymous access to every draft address; parallel runs
of `publish_social`; termination and timeout at every step; a source changed,
withdrawn or outdated one second before publishing.

## Open points

- The name overlaps with an existing offer at another domain, which the owner
  knows. Name, logo and identity stay. A professional check of older trademark and
  name rights and of the licences has not been made; by decision of the owner it does
  not hold up the technical work.
- Whether a link to the legal notice in the profile is enough for a social media
  channel is not confirmed by an official source. To be clarified before gate 2.
