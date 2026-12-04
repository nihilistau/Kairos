import { useEffect, useRef, useState } from 'react'
import { loadAvatar } from './live/avatar.js'
import { Driver } from './live/drive.js'
import * as speech from './speech.js'
import { moodOf, moodWord } from './tags.js'

/* A LOOK THAT IS ALIVE (2026-12-04).
 *
 * Some of her looks have a live build: the look's own video rebuilt (in the separate Avatar3
 * project) as a WebGL mesh puppet that is DRIVEN instead of replayed, installed by
 * tools/avatar_live_install.py under <avatar root>/live/<look id>/. Portrait shows this in place
 * of the look's <video> when the build exists, and the video when it does not or when this
 * fails (`onFail`): the look is never lost, only made still-er.
 *
 * WHAT DRIVES IT — her state, nothing invented:
 *   speaking  → the jaw follows the loudness of the sentence playing now (speech.onAudio), and
 *               she looks at him while she talks. An avatar whose mouth never opens in its
 *               source (silver) has speech off in its build and keeps its lips closed.
 *   mood      → one of the build's mood presets (calm / happy / sad / sleepy), through the
 *               same face table the SVG face reads (tags.moodOf), so the two cannot disagree
 *   thinking  → her gaze drifts up and aside
 *   attention → she looks at him while he types to her
 *   otherwise → the build's procedural idle: breathing, blinks, saccades, small motion
 *
 * The vendored renderer and driver in ./live/ are Avatar3's, byte for byte (G-ROOM-LIVE).
 */

// moodOf(word).face → the build's presets. A face with no matching preset is calm, never a guess.
const FACE_TO_LIVE = { bright: 'happy', smirk: 'happy', soft: 'calm', calm: 'calm', down: 'sad', sharp: 'calm', wide: 'calm' }
const WORD_TO_LIVE = { sleepy: 'sleepy', tired: 'sleepy', drowsy: 'sleepy', exhausted: 'sleepy' }

export function liveMood(word, available) {
  const w = moodWord(word)
  const m = WORD_TO_LIVE[w] || FACE_TO_LIVE[moodOf(word).face] || 'calm'
  return available.includes(m) ? m : (available.includes('calm') ? 'calm' : available[0])
}

export const liveUrl = (look) => `/v1/wardrobe/live/${encodeURIComponent(look)}/live.json`

let ac = null    // one AudioContext for the room; resumed on his first click (autoplay policy)
function audioCtx() {
  if (!ac) {
    const C = window.AudioContext || window.webkitAudioContext
    if (!C) return null
    ac = new C()
    const wake = () => { ac.resume().catch(() => {}) }
    document.addEventListener('pointerdown', wake, true)
    document.addEventListener('keydown', wake, true)
  }
  return ac
}

export default function LiveLook({ look, mood, thinking, onFail, onReady }) {
  const cv = useRef(null)
  const drv = useRef(null)
  const [ready, setReady] = useState(0)     // bumps when a build is running, so the effects below re-apply
  const state = useRef({ mood, thinking })
  state.current = { mood, thinking }

  useEffect(() => {
    let alive = true, av = null, d = null
    const offs = []
    loadAvatar(liveUrl(look), cv.current).then(a => {
      if (!alive) return
      av = a
      d = new Driver(av, { seed: Math.floor(Math.random() * 1e9), mood: liveMood(state.current.mood, Object.keys(av.spec.drive.moods || {})) })
      drv.current = d
      d.start()
      setReady(r => r + 1)
      onReady && onReady()
      // SPEAKING: each sentence's audio, analysed from a captured copy
      offs.push(speech.onAudio(el => {
        const c = audioCtx(); if (!c || !el.captureStream) return
        try {
          const an = c.createAnalyser(); an.fftSize = 512
          c.createMediaStreamSource(el.captureStream()).connect(an)
          d.attachAnalyser(an)
          const end = () => d.attachAnalyser(null)
          el.addEventListener('ended', end, { once: true }); el.addEventListener('pause', end, { once: true })
        } catch (_) { /* a face that cannot hear her still breathes */ }
      }))
      offs.push(speech.onChange(s => { if (s.playing) d.lookAt(0, 0, 2) }))
      // ATTENTION: he is typing to her
      const typing = e => { if (e.target && e.target.closest && e.target.closest('textarea, input')) d.lookAt(0, 0, 2.5) }
      document.addEventListener('keydown', typing, true)
      offs.push(() => document.removeEventListener('keydown', typing, true))
    }).catch(err => {
      console.warn('[live look]', look, err)
      if (alive) onFail && onFail(err)
    })
    return () => {
      alive = false
      offs.forEach(f => { try { f() } catch (_) {} })
      if (d) d.stop()
      drv.current = null
      // a WebGL context per look he has seen would pile up: give this one back
      try { av && av.gl.getExtension('WEBGL_lose_context')?.loseContext() } catch (_) {}
    }
  }, [look])

  // MOOD
  useEffect(() => {
    const d = drv.current; if (!d) return
    try { d.setMood(liveMood(mood, Object.keys(d.moods))) } catch (_) {}
  }, [mood, ready])

  // THINKING: eyes up and aside, held while she thinks
  useEffect(() => {
    const d = drv.current; if (!d || !thinking) return
    d.lookAt(0.5, -0.4, 4)
    const t = setInterval(() => d.lookAt(0.5, -0.4, 4), 3000)
    return () => clearInterval(t)
  }, [thinking, ready])

  return <canvas ref={cv} className="por-look por-live" />
}
