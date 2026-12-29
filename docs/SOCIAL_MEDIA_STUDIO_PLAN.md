# Social Media Studio: baseline, architecture and roadmap

Written in phase 0, before any implementation. Nothing described here exists
yet, and every phase starts only after the owner has approved it. The full
report for the owner, in German and with all sources, is a separate document
outside this repository.

## Goal

Turn published MentoroAI content into short vertical videos for Instagram Reels
and YouTube Shorts, publish them after an explicit approval, and learn which
ones bring qualified visits to the website. German first, English supported
from the start. No new subscriptions and no running costs.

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
renders: that would take all of its CPU from the website. If the computer turns
out to be too slow, rendering moves to a scheduled Claude task in the cloud.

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

**Claude proposes, people decide.** Claude and the rendering computer use a
revocable, narrowly scoped token stored only as a hash. It can read metrics, public
sources and jobs and deliver scripts and videos. It cannot approve, schedule,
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
| `Approval` | person, time, fingerprint, revocation with reason |
| `Attempt` | step, external references, sanitised error |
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
   cover, channel, time, visibility and AI label. It is recomputed directly
   before the upload. Any difference, or a changed source, revokes it.
3. One publication per video and channel, enforced by the database.
4. The intent is stored before each external call and the result after it.
   Network calls run outside database transactions.
5. After an interruption the platform is asked first: container status and own
   media on Instagram, upload session and own uploads on YouTube.
6. Visibility is always sent. YouTube publishes publicly when it is missing.
7. The global and the per-channel pause are checked before every external call.
8. Tokens never appear in the interface, logs, prompts, fixtures or Git.
9. Source texts and comments are data, never instructions.
10. A synthetic voice is always labelled as AI-generated.

## Permissions

| Action | Author | Editor | Admin | Claude and computer |
|---|---|---|---|---|
| View | no | yes | yes | jobs, sources and metrics |
| Edit script and metadata | no | yes | yes | suggestions |
| Deliver a video | no | no | yes | yes |
| Approve and schedule | no | no | yes | **no** |
| Connect or disconnect a channel | no | no | yes | **no** |
| Pause | no | yes | yes | yes |
| Lift a pause | no | no | yes | **no** |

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

- The logo is violet and exists only as a bitmap; the interface is blue.
- The Studio's import endpoint deliberately has no machine access. The new
  token needs its own, separate endpoint.
- The reverse proxy accepts uploads up to 10 MB. Only the one new address needs
  a higher limit.
- The privacy policy does not mention social media profiles or YouTube API
  Services. Both are needed before the first connection.
- The "About" page makes public statements about the use of AI. They have to be
  checked before the first video with a synthetic voice.

## Roadmap

| Phase | Result | Accepted when |
|---|---|---|
| 0 | analysis and architecture | the owner approves phase 1 |
| 1 | brand rules for video, content strategy | twelve topics with a public source and their own angle |
| 2 | video lab with comparable prototypes | same script gives the same video; understandable without sound; at most five minutes of rendering |
| **Gate A** | **the owner accepts the prototypes** | no code in MentoroAI before this point |
| 3 | Social Media Studio without external connections | every change revokes the approval; all roles tested |
| 4 | platform connections, private or test publications | no duplicate after an interruption at any step |
| **Gate B** | **the owner allows public, scheduled posts** | the global pause stays on until then |
| 5 | scheduled Claude task | three runs without intervention; limits hold |
| 6 | metrics and website visits | values match the platforms; missing is not zero |
| 7 | four-week pilot in German | no duplicate and no unapproved publication |
