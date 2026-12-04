"""G-ROOM-LIVE — a live look is served only from its own folder, its renderer is Avatar3's
byte for byte, and it can never cost her the look or her voice.

A made look can have a live build (tools/avatar_live_install.py → <avatar root>/live/<id>/), shown
by ui/src/room/LiveLook.jsx in place of the look's video. What this gate holds:

1. THE ROUTE'S RULES LIVE IN ONE SEAM. `wardrobe.live_file` decides what
   /v1/wardrobe/live/<id>/<file> may serve, and app.py only calls it. Driven here in a sandbox:
   a made look's files are served; a look that is not made, a traversal, a hidden file, a
   subfolder and a type the renderer never asks for are all refused.
2. THE VENDORED RENDERER IS NOT EDITED HERE. ui/src/room/live/{avatar,drive}.js carry the
   sha256 of their Avatar3 body; a local edit makes two diverging copies of one truth (AGENTS §0).
3. THE LOOK IS NEVER LOST. Portrait keeps clip > look > face; inside the look, live comes first
   and falls back to the look's video when the build is absent (HEAD 404) or fails (`onFail`).
4. HER VOICE IS NEVER REROUTED. Nothing in the room pulls an element into WebAudio
   (createMediaElementSource / attachAudio): the face analyses a captureStream() copy, so a
   suspended AudioContext cannot silence her.
5. EVERY FACE HAS A LIVE MOOD. Each face in tags.MOODS maps to a preset in LiveLook, so a new
   face does not silently fall back.
"""
from __future__ import annotations

import hashlib
import json
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)
sys.path.insert(0, ROOT)
from _gate import check, finish, sandbox, utf8_stdout  # noqa: E402
import _src as _srcmod  # noqa: E402

utf8_stdout()
sb = sandbox("g_room_live")
AVD = os.environ["SP_AVATAR_DIR"]
os.makedirs(AVD, exist_ok=True)
with open(os.path.join(AVD, "wants.jsonl"), "a", encoding="utf-8") as f:
    f.write(json.dumps({"id": "w900", "want": "a gate's look", "state": "made", "kind": "look", "file": "w900.png"}) + "\n")
    f.write(json.dumps({"id": "w901", "want": "a gate's unmade look", "state": "wanted", "kind": "look"}) + "\n")

from harness.control import wardrobe as WD  # noqa: E402

src = lambda *p: open(os.path.join(ROOT, *p), encoding="utf-8").read()

print("1. THE ROUTE'S RULES LIVE IN ONE SEAM (wardrobe.live_file)")
for wid in ("w900", "w901"):
    d = WD.live_dir(wid); os.makedirs(d, exist_ok=True)
    for n in ("live.json", "key000.png", "notes.txt", ".hidden.json", "install.json"):
        open(os.path.join(d, n), "w").write("{}")
os.makedirs(os.path.join(WD.live_dir("w900"), "sub"), exist_ok=True)
open(os.path.join(WD.live_dir("w900"), "sub", "x.png"), "w").write("")
open(os.path.join(WD.live_dir(), "outside.json"), "w").write("{}")
got = WD.live_file("w900", "live.json")
check("a made look's live.json is served as JSON", bool(got) and got[1] == "application/json"
      and os.path.realpath(got[0]) == os.path.realpath(os.path.join(WD.live_dir("w900"), "live.json")), got)
check("...and its texture as PNG", (WD.live_file("w900", "key000.png") or [None, None])[1] == "image/png")
for wid, name, why in (("w901", "live.json", "a look that is not made"),
                       ("w999", "live.json", "a look that does not exist"),
                       ("w900", "../outside.json", "a traversal out of the look's folder"),
                       ("w900", "..\\outside.json", "a backslash traversal"),
                       ("w900", "..", "the parent itself"),
                       ("w900", ".hidden.json", "a hidden file"),
                       ("w900", "sub/x.png", "a subfolder"),
                       ("w900", "notes.txt", "a type the renderer never asks for"),
                       ("w900", "install.json", "the install record (a machine path in it)"),
                       ("w900", "missing.png", "a file that is not there"),
                       ("", "live.json", "no look id"),
                       ("w900", "", "no file name")):
    check("refused: %s" % why, WD.live_file(wid, name) is None, (wid, name))
app = _srcmod.pkg("harness", "server")      # the package, not one file of it (G-SRC-TRAP)
seg = app[app.index('_base.startswith("/v1/wardrobe/live/")'):app.index('if _base == "/v1/wardrobe/look"')]
check("app.py's live route calls the seam", "WD.live_file(" in seg, seg[:200])
check("...and builds no path of its own", "os.path.join" not in seg and "realpath" not in seg)

print("\n2. THE VENDORED RENDERER IS AVATAR3'S, UNEDITED")
for f in ("avatar.js", "drive.js"):
    raw = open(os.path.join(ROOT, "ui", "src", "room", "live", f), "rb").read().replace(b"\r\n", b"\n")
    m = re.search(rb"// avatar3-sha256: ([0-9a-f]{64})\n", raw)
    body = raw[m.end():] if m else b""
    check("%s: the body matches the sha256 it was vendored with" % f,
          bool(m) and hashlib.sha256(body).hexdigest() == m.group(1).decode(),
          "edit it in Avatar3 and re-vendor" if m else "no avatar3-sha256 header")

print("\n3. THE LOOK IS NEVER LOST (Portrait.jsx)")
por = src("ui", "src", "room", "Portrait.jsx")
i_clip, i_look, i_live = por.find("{clip ? ("), por.find(") : look ? ("), por.find("alive ? (")
i_vid, i_face = por.find("l.id === look && l.moves"), por.find("<Avatar mood={mood}")
check("the order is clip, then look (live, then its video), then her face",
      0 < i_clip < i_look < i_live < i_vid < i_face, (i_clip, i_look, i_live, i_vid, i_face))
check("live is shown only for a look whose build answered", "live[look] === true" in por)
check("a build that fails falls back to the video", re.search(r"onFail=\{\(\) => setLive\(m => \(\{ \.\.\.m, \[look\]: false \}\)\)\}", por) is not None)
ll = src("ui", "src", "room", "LiveLook.jsx")
check("LiveLook reports a failed load", re.search(r"\.catch\(err => \{[^}]*onFail", ll, re.S) is not None)
check("...and gives its WebGL context back on unmount", "loseContext()" in ll)

print("\n4. HER VOICE IS NEVER REROUTED")
hits = []
for dp, _, fs in os.walk(os.path.join(ROOT, "ui", "src")):
    if os.path.basename(dp) == "live":
        continue                       # the vendored driver keeps attachAudio for Avatar3's own demo
    for f in fs:
        if f.endswith((".js", ".jsx")):
            t = open(os.path.join(dp, f), encoding="utf-8").read()
            for pat in ("createMediaElementSource", "attachAudio("):
                if pat in t:
                    hits.append("%s: %s" % (f, pat))
check("nothing in the room pulls an element into WebAudio", not hits, hits)
check("the face hears a captured copy", "captureStream()" in ll and "attachAnalyser(" in ll)
sp = src("ui", "src", "room", "speech.js")
check("speech.js tells the face about each sentence, as a listener only",
      "export function onAudio" in sp and "emitAudio(a)" in sp and "const a = new Audio(url)" in sp
      and "createMediaElementSource" not in sp)

print("\n5. EVERY FACE HAS A LIVE MOOD")
tags = src("ui", "src", "room", "tags.js")
faces = set(re.findall(r"face:\s*'(\w+)'", tags))
m = re.search(r"const FACE_TO_LIVE = \{([^}]*)\}", ll)
mapped = set(re.findall(r"(\w+):", m.group(1))) if m else set()
check("tags.MOODS has faces to map", len(faces) >= 5, faces)
check("each one maps to a live preset", faces <= mapped, sorted(faces - mapped))

print("\n6. A BUILD IS INSTALLED ONLY OVER THE LOOP IT WAS MADE FROM (tools/avatar_live_install.py)")
sys.path.insert(0, os.path.join(ROOT, "tools"))
try:
    import avatar_live_install as ALI  # noqa: E402
except ModuleNotFoundError:
    # the Kairos export ships the live runtime but not the installer (it reads Avatar3)
    from _gate import omit  # noqa: E402
    omit("§6", "tools/avatar_live_install.py is not in this tree")
    finish("G-ROOM-LIVE")
A3 = os.path.join(sb, "Avatar3")
with open(os.path.join(AVD, "wants.jsonl"), "a", encoding="utf-8") as f:
    f.write(json.dumps({"id": "w902", "want": "a gate's one-off look", "state": "made", "kind": "look",
                        "file": "w902.png", "loop": "w902.webm"}) + "\n")
os.makedirs(os.path.join(AVD, "looks"), exist_ok=True)
open(os.path.join(AVD, "looks", "w902.webm"), "wb").write(b"her loop")
for d in ("misc_vid", os.path.join("avatars", "w902"), os.path.join("avatars", "w903"), "pinkx_vid",
          os.path.join("avatars", "pinkx")):
    os.makedirs(os.path.join(A3, d), exist_ok=True)
open(os.path.join(A3, "misc_vid", "w902.webm"), "wb").write(b"her loop")
open(os.path.join(A3, "avatars", "w902", "key000.png"), "wb").write(b"png")
json.dump({"name": "w902-live", "layers": [{"tex": "layers/key000.png"}]},
          open(os.path.join(A3, "avatars", "w902", "live.json"), "w"))
os.makedirs(os.path.join(A3, "avatars", "w902", "layers"), exist_ok=True)
open(os.path.join(A3, "avatars", "w902", "layers", "key000.png"), "wb").write(b"png")


def refused(fn):
    try:
        fn()
    except SystemExit as e:
        return str(e)
    return None


check("a one-off build finds its video in misc_vid/",
      ALI.source_video(os.path.join(A3, "avatars", "w902"), "w902") == os.path.join(A3, "misc_vid", "w902.webm"))
check("...and is refused under another look's id",
      "not w900" in (refused(lambda: ALI.source_video(os.path.join(A3, "avatars", "w902"), "w900")) or ""))
check("a one-off build with no video is refused",
      "no " in (refused(lambda: ALI.source_video(os.path.join(A3, "avatars", "w903"), "w903")) or ""))
check("an outfit build whose *_vid/ lacks the look is refused",
      refused(lambda: ALI.source_video(os.path.join(A3, "avatars", "pinkx"), "w902")) is not None)
m = ALI.install(os.path.join(A3, "avatars", "w902"), "w902")
check("a one-off build over her own loop installs", sorted(m["files"]) == ["key000.png", "live.json"], m["files"])
open(os.path.join(A3, "misc_vid", "w902.webm"), "wb").write(b"another video")
check("...and a build from a video that is not her loop is refused",
      "not her w902 loop" in (refused(lambda: ALI.install(os.path.join(A3, "avatars", "w902"), "w902")) or ""))

finish("G-ROOM-LIVE")
