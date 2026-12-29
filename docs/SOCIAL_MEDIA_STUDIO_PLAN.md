# Social Media Studio: baseline, architecture and roadmap

Written in phase 0, before any implementation. Nothing described here exists
yet, and every phase starts only after the owner has approved it. The owner has
confirmed the hybrid operation and asked for a new visual identity for the whole
project; neither the blue of the website nor the violet of the logo is binding.
The full report for the owner, in German and with all sources, is a separate
document outside this repository.

## Goal

Turn published MentoroAI content into short vertical videos for Instagram Reels
and YouTube Shorts, publish them after an explicit approval, and learn which
ones bring qualified visits to the website. German first, English supported
from the start. No paid service or subscription without the owner's explicit
approval, given for that service.

## Baseline

| | |
|---|---|
| Base | `dev` at `a79e41e` (merge of #282) |
| Python / Django | 3.12 / 5.2.20 |
| Background work | cron runs `publish_scheduled` every minute; Celery is configured but no task uses it |
| Media | `FileSystemStorage`, public by address |
| Roles | `core/authz.py`: Author, Editor, Admin group, superuser |
| Analytics | GA4 through GTM, only after consent; none in the Studio |
| `AGENTS.md`, `CLAUDE.md` | do not exist; `CONTRIBUTING.md`, `DESIGN.md`, `PRODUCT.md` and `docs/` apply |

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

**HTML and CSS templates, captured by Playwright, encoded by FFmpeg.** Every
frame is set explicitly, so the same script gives the same video. HyperFrames
(Apache 2.0) is compared in phase 2. Remotion is not used: its licence is not a
free software licence, and it requires React.

**Piper for speech, behind a replaceable interface.** Voice
`de_DE-thorsten-medium` (CC0 data). `de_DE-thorsten-high` must not be used: it
descends from a voice that excludes commercial use. On Intel Macs
`onnxruntime` has to stay at 1.23.2, the last release with packages for them.

**Claude proposes, the owner decides.** Claude and the rendering computer use a
revocable, narrowly scoped token stored only as a hash. It can read metrics,
public sources and jobs, and deliver scripts and videos. It cannot approve, schedule,
publish, connect a channel or lift a pause.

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
| Publication | approval required, approved, scheduled, uploading, published, failed, cancelled, **needs clarification** |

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
6. Visibility is always sent. YouTube publishes publicly when it is missing.
7. The global and the per-channel pause are checked before every external call.
8. Tokens never appear in the interface, logs, prompts, fixtures or Git.
9. Source texts and comments are data, never instructions.
10. A synthetic voice is always labelled as AI-generated.
11. Platform rules and API versions are checked against the official pages at the
    start of phase 4, before gate B and then every three months. The date of the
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
is set up and tested in phase 3.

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
| Metrics (phase 6) | `instagram_business_manage_insights` | `yt-analytics.readonly` |
| Upload | Meta fetches a public URL | resumable upload |
| Token | 60 days, renewed before expiry | refresh token; the project must be "In production" |

YouTube gets its own Google Cloud project. The project used for signing in to
the website stays untouched, so warnings or reviews cannot affect visitors.

Meta's pages contradict each other on whether an app for one's own account
needs App Review. Phase 4 starts with that test.

## Conflicts found, not changed

- The logo is violet and exists only as a bitmap; the interface is blue. Phase 1A
  replaces both as a starting point.
- The account used by Claude in the Studio is an Admin at present. The approval
  above does not depend on that being changed.
- The Studio's import endpoint deliberately has no machine access. The new
  token needs its own, separate endpoint.
- The reverse proxy accepts uploads up to 10 MB. Only the one new address needs
  a higher limit.
- `static/img/example.svg`, a placeholder in the editor, comes from SVG Repo
  without a documented licence. Phase 1B replaces it.
- The privacy policy does not mention social media profiles or YouTube API
  Services. Both are needed before the first connection.
- The "About" page makes public statements about the use of AI. They have to be
  checked before the first video with a synthetic voice.

## Roadmap

Hours are Claude's working time, estimated and not measured. Waiting for the
owner, Meta or Google is not included.

| Phase | Result | Hours | Accepted when |
|---|---|---|---|
| 0 | analysis and architecture | done | the owner accepts this plan |
| 1A | brand development: at least four different visual directions | 3 to 5 | the owner chooses a direction |
| 1B | design system and graphics in the chosen direction | 5 to 8 | all assets with source file, licence and formats; contrast checked in light and dark |
| 1C | content strategy, Reel and Shorts templates, animations | 3 to 5 | twelve topics with a public source and their own angle; templates in both languages |
| 2 | video lab with comparable prototypes, measured on the Intel Mac | 3 to 5 | same script gives the same video; understandable without sound; at most five minutes of rendering on that Mac |
| **Gate A** | **the owner accepts the prototypes** | | no code in MentoroAI before this point |
| 3 | Social Media Studio without external connections | 7 to 10 | an agent with superuser rights cannot approve; drafts are not reachable without signing in |
| 4 | platform connections, private or test publications | 4 to 6 | no duplicate after an interruption or timeout at any step, nor with two processes |
| **Gate B** | **the owner allows public, scheduled posts** | | the global pause stays on until then |
| 5 | scheduled Claude task | 2 to 3 | three runs without intervention; limits hold |
| 6 | metrics and website visits | 2 to 3 | values match the platforms; missing is not zero |
| 7 | four-week pilot in German | about 2 | no duplicate and no unapproved publication |

Phases 1A to 7 take about 31 to 47 hours. The estimates for 1B and 1C rest on the
inventory from phase 1A: 37 kinds of assets, of which 23 are new, 8 are adapted,
2 are replaced and 4 stay. Reel templates and animations are counted in 1C only.
The largest open factor is whether topic images can be assembled from shared
elements or have to be drawn one by one; that depends on the chosen direction.

**Not included: moving the website and the newsletter to the new identity.** 1B
delivers the design system and the graphics, but changes nothing in production.
The move is a project step of its own with its own approval, roughly 6 to 12
hours. The videos do not have to wait for it, but the website should follow
before the public start, so that visitors recognise the brand.

Tests that phase 3 and 4 must contain: approval by a superuser, by the owner's
session without a passkey, with a reused and with a foreign signature; a direct
change in the database; anonymous access to every draft address; parallel runs
of `publish_social`; termination and timeout at every step; a source changed,
withdrawn or outdated one second before publishing.
