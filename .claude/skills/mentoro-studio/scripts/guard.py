#!/usr/bin/env python3
"""
PreToolUse hook of the skill mentoro-studio: stops calls that would approve, publish,
plan, archive or delete in the Studio. A net below the instructions, not a permission
system: it recognises addresses in the text of a call, not a click on a button.
"""
import json
import re
import sys

FORBIDDEN = re.compile(
    r"/action/(approve|request_rework|publish|archive|restore_to_draft|plan|unplan)\b"
    r"|/studio/reviews/[a-z]+/\d+"
    r"|/studio/[\w/]+/delete/"
    r"|/deleted/[\w-]+/\d+/recover"
    r"|manage\.py\s+(shell|dbshell|publish_scheduled|changepassword|createsuperuser)\b"
    r"|/admin/",
    re.IGNORECASE,
)

try:
    call = json.load(sys.stdin)
except ValueError:
    sys.exit(0)
found = FORBIDDEN.search(json.dumps(call.get("tool_input", {}), ensure_ascii=False))
if found:
    print(f"mentoro-studio does not do this ({found[0]}). Approving, publishing, planning, archiving "
          "and deleting are decisions of a person. Report it instead.", file=sys.stderr)
    sys.exit(2)
