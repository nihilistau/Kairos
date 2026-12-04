import { useEffect, useRef, useState } from 'react'
import Avatar from './Avatar.jsx'
import LiveLook, { liveUrl } from './LiveLook.jsx'
import * as api from '../api.js'

/* THE PORTRAIT — her, on the canvas, where he put her.
 *
 * NOT "Stage": apps/Stage.jsx is the ROLEPLAY stage and owns the `stg-` prefix.
 * G-ROOM-CSS caught the collision on the first build, which is the whole reason
 * that gate exists. Two things with one name in one room is the bug, not the
 * class list.
 *
 * She was a 46px circle at the foot of the dock. That is a contact chip, not a person:
 * the generated set is a PORTRAIT, painted at a 3:4 rectangle, and cropping it to a
 * circle threw away most of the frame — the chains, the rain-blurred city, everything
 * below the jaw. The operator's words were "make it a rectangle again, slightly larger
 * than it was before, actually on the canvas".
 *
 * MOVABLE AND RESIZABLE, AND IT REMEMBERS. Position and size persist to localStorage,
 * because a panel that resets to the corner every reload is one he stops arranging. It
 * defaults to the top right — the space he circled on the screenshot.
 *
 * IT SHOWS WHAT SHE CHOSE. When she has put a clip on his screen this plays it; otherwise
 * it is her face at whatever she is wearing. The tier is never named by this component —
 * it asks the server what to show and the server resolves it under his ceiling, so a
 * gated asset is unrequestable rather than requested-and-refused.
 */
const KEY = 'kairos.portrait.box'
const MIN_W = 180, MIN_H = 200

/* THE DESKTOP'S OWN BOX, not the window's. The Portrait lives in .desktop, which starts
 * below the top bar and stops above the taskbar, so its coordinates are desktop-local.
 * Clamping against innerHeight minus a bar height worked until a second bar arrived
 * (stage 3): the "she must always be reachable" floor then put her fully under the
 * taskbar (final review, I1). The fallback, before the element exists, is the window. */
const STRIP = 60   // the grabbable height kept on screen when she is dragged low
function area(el) {
  const d = el && el.closest('.desktop')
  return d ? { w: d.clientWidth, h: d.clientHeight } : { w: window.innerWidth || 1280, h: window.innerHeight || 800 }
}

/* THE DEFAULT BOX FITS THE DESKTOP (redesign stage 6, final wave). It was
 * x = max(120, width - 400) at 340 wide, so at a 375px phone it ran from 120 to 460: the
 * desktop clips it, but its scrollWidth grew by 85px and a focus scrolled the whole desktop
 * sideways with no way back. Now the top right as before where there is room, pulled left
 * until its right edge is the desktop's, and never wider than the desktop. A box he has
 * placed himself is his; only the default is fitted. */
export function defaultBox(a) {
  const w = Math.min(340, a.w)
  return { x: Math.max(0, Math.min(Math.max(120, a.w - 400), a.w - w)), y: 24, w, h: 440 }
}

/* ONE PICTURE FADES INTO THE NEXT (2026-12-04). Every branch below used to swap its element
 * outright, so changing looks was a cut. The outgoing picture now stays mounted, keyed as it
 * was (a live look keeps breathing, a video keeps playing), and fades out over the incoming
 * one. `k` names what is shown; only a change of `k` fades. */
const FADE_MS = 600
function Fade({ k, children }) {
  const cur = useRef({ k, node: children })
  const [out, setOut] = useState(null)
  if (cur.current.k === k) cur.current.node = children
  useEffect(() => {
    if (cur.current.k === k) return
    setOut(cur.current)
    cur.current = { k, node: children }
    const t = setTimeout(() => setOut(null), FADE_MS)
    return () => clearTimeout(t)
  }, [k])
  const layers = out && out.k !== k ? [out, { k, node: children }] : [{ k, node: children }]
  return layers.map((l, i) => (
    <div key={l.k} className={'por-fade' + (layers.length > 1 ? (i === 0 ? ' por-fade-out' : ' por-fade-in') : '')}>
      {l.k === k ? children : l.node}
    </div>
  ))
}

function load() {
  try {
    const b = JSON.parse(localStorage.getItem(KEY) || 'null')
    if (b && typeof b.w === 'number') return b
  } catch (_) { /* a corrupt box must not cost her a stage */ }
  return null
}

export default function Portrait({ mood, thinking }) {
  // `fresh` marks the default until it has been fitted to the desktop's own box on mount
  // (before the element exists, area() can only measure the window)
  const [box, setBox] = useState(() => load() || { ...defaultBox(area(null)), fresh: true })
  const [wd, setWd] = useState(null)
  // look id -> true (a live build answers) | false (none, or it failed here); unknown = not asked yet
  const [live, setLive] = useState({})
  const drag = useRef(null)
  const el = useRef(null)

  useEffect(() => {
    let alive = true
    const load = () => api.wardrobe().then(d => alive && setWd(d)).catch(() => {})
    load()
    const t = setInterval(load, 5000)
    return () => { alive = false; clearInterval(t) }
  }, [])

  const save = (b) => { setBox(b); try { localStorage.setItem(KEY, JSON.stringify(b)) } catch (_) {} }

  /* SHE MUST ALWAYS BE REACHABLE. The default is computed from innerWidth at first
   * render, and a stored box was saved against whatever screen he had last time — so
   * either can land her entirely off the canvas, where there is no way to drag her back.
   * Measured: default x=942 in a 420px-wide window. Clamped on mount and on every
   * resize, keeping a grabbable strip on screen rather than snapping her to a corner.
   * The same floor holds while she is dragged, so she cannot be dropped out of reach. */
  useEffect(() => {
    const clamp = () => setBox(b0 => {
      const a = area(el.current)
      // the default is fitted to the desktop first (and, unchanged below, not saved: it is not his arrangement)
      const b = b0.fresh ? defaultBox(a) : b0
      const maxX = Math.max(0, a.w - 90)
      const maxY = Math.max(0, a.h - STRIP)
      const w = Math.min(b.w, Math.max(MIN_W, a.w - 20))
      const h = Math.min(b.h, Math.max(MIN_H, a.h - 20))
      const x = Math.min(Math.max(0, b.x), maxX)
      const y = Math.min(Math.max(0, b.y), maxY)
      if (x === b.x && y === b.y && w === b.w && h === b.h) return b
      const nb = { x, y, w, h }
      try { localStorage.setItem(KEY, JSON.stringify(nb)) } catch (_) {}
      return nb
    })
    clamp()
    window.addEventListener('resize', clamp)
    return () => window.removeEventListener('resize', clamp)
  }, [])

  const onDown = (e) => {
    if (e.target.closest('button') || e.target.closest('.por-grip')) return
    e.preventDefault()
    // The grab point and the box AT THE MOMENT OF GRABBING. Reading `box` inside the
    // move handler instead would compound each frame's delta onto the previous one and
    // the panel would accelerate away from the cursor.
    const a = area(el.current)
    drag.current = { mx: e.clientX, my: e.clientY, ...box,
                     maxX: Math.max(0, a.w - 90), maxY: Math.max(0, a.h - STRIP) }
    const onMove = (ev) => {
      const d = drag.current; if (!d) return
      save({ w: d.w, h: d.h,
             x: Math.min(d.maxX, Math.max(0, d.x + (ev.clientX - d.mx))),
             y: Math.min(d.maxY, Math.max(0, d.y + (ev.clientY - d.my))) })
    }
    const up = () => {
      drag.current = null
      window.removeEventListener('mousemove', onMove)
      window.removeEventListener('mouseup', up)
    }
    window.addEventListener('mousemove', onMove)
    window.addEventListener('mouseup', up)
  }

  const onResize = (e) => {
    e.preventDefault(); e.stopPropagation()
    const s = { mx: e.clientX, my: e.clientY, ...box }
    const onMove = (ev) => save({
      x: s.x, y: s.y,
      w: Math.max(MIN_W, s.w + (ev.clientX - s.mx)),
      h: Math.max(MIN_H, s.h + (ev.clientY - s.my)),
    })
    const up = () => {
      window.removeEventListener('mousemove', onMove)
      window.removeEventListener('mouseup', up)
      document.body.classList.remove('resizing')
    }
    document.body.classList.add('resizing')
    window.addEventListener('mousemove', onMove)
    window.addEventListener('mouseup', up)
  }

  const clip = wd && wd.clip
  const look = wd && wd.look
  /* THE CAPTION DESCRIBES WHAT IS IN THE FRAME. It used to be `tier_words[shown]`
     unconditionally, so with a look on, the picture was the silver nightie and the words
     underneath said "a black lace bra and panties" — the outfit under it. The server
     computes this once now (wardrobe.wearing_now) in the same precedence this component
     paints in, which is the only arrangement where the two cannot drift. */
  const wearing = wd && wd.wearing_now

  /* IS THIS LOOK ALIVE? Asked once per look; a 404 means no build, and the video plays. */
  useEffect(() => {
    if (!look || look in live) return
    fetch(liveUrl(look), { method: 'HEAD' })
      .then(r => setLive(m => ({ ...m, [look]: r.ok })))
      .catch(() => setLive(m => ({ ...m, [look]: false })))
  }, [look])
  const alive = look && live[look] === true
  const frameKey = clip ? 'clip:' + clip : look ? (alive ? 'live:' : 'look:') + look : 'face'
  return (
    <div ref={el} className="por" style={{ left: box.x, top: box.y, width: box.w, height: box.h }}
         onMouseDown={onDown}>
      <div className="por-frame"><Fade k={frameKey}>
        {clip ? (
          /* SHE PUT THIS HERE. It loops and it is muted by default — a video that
             starts talking at him from the corner of the room is a jump-scare, not
             an intimacy. */
          <video className="por-clip" key={clip} autoPlay loop muted playsInline
                 src={`/v1/wardrobe/file?id=${encodeURIComponent(clip)}`} />
        ) : look ? (
          /* A LOOK SHE ASKED FOR AND IS WEARING. Ranked under a clip because a clip is
             something she deliberately PUT on his screen, while a look is just what she
             has on — the more deliberate act wins the frame.
             It BREATHES when the loop was grown from it, and falls back to the still
             when it was not: a look with no motion is still a look. */
          /* AND IT IS ALIVE when Avatar3 rebuilt its video as a puppet (LiveLook.jsx): the
             same picture, driven by her voice, mood and attention instead of replayed. If the
             build fails here (no WebGL, a bad file) the look falls back to its video. */
          alive ? (
            <LiveLook look={look} mood={mood} thinking={thinking}
                      onFail={() => setLive(m => ({ ...m, [look]: false }))} />
          ) : (wd.looks || []).some(l => l.id === look && l.moves) ? (
            <video className="por-look" key={look + ':loop'} autoPlay loop muted playsInline
                   src={`/v1/wardrobe/look?id=${encodeURIComponent(look)}&kind=loop`} />
          ) : (
            <img className="por-look" key={look} alt=""
                 src={`/v1/wardrobe/look?id=${encodeURIComponent(look)}`} />
          )
        ) : (
          <Avatar mood={mood} thinking={thinking} speaking={false} />
        )}
      </Fade></div>
      <div className="por-foot">
        <span className="por-mood">{mood || '—'}</span>
        {wearing ? <span className="por-wear" title={wearing.about}>{wearing.words}</span> : null}
        {/* the "held by your ceiling" badge left 2026-08-24 (audit R4): resolve()
            returns clamped:false as a CONSTANT since tiers stopped being a ladder —
            this branch could never render, and it was the last reader of the
            tier_words back-compat key the server was waiting to delete. */}
        {clip ? (
          <button className="por-stop" title="take it down"
                  onClick={() => api.wardrobeSet({ clip: '', by: 'him' }).then(setWd)}>×</button>
        ) : null}
      </div>
      <div className="por-grip" onMouseDown={onResize} title="resize" />
    </div>
  )
}
