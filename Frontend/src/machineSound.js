// Machine sounds made in the browser (Web Audio): no sound files, works offline.
//   engine: a diesel generating set at a fixed 1,500 rpm. Its rotation is 25 Hz and a 4-cylinder, 4-stroke
//           engine fires twice per turn (50 Hz), so the sound is built on 25 / 50 Hz with their harmonics
//           (laptop speakers cannot play 25-50 Hz itself, the harmonics carry the "throb"), plus filtered
//           noise for intake and exhaust, pulsed at the firing rhythm.
//   pump:   an electric motor: 50 Hz mains hum and its 100 Hz magnetic hum, a soft whine, water noise.
//   alarm:  a double beep every second while any part is red.

let ctx = null
let engine = null   // { stop() }
let alarm = null    // interval id

function audio() {
  if (!ctx) ctx = new (window.AudioContext || window.webkitAudioContext)()
  if (ctx.state === "suspended") ctx.resume()
  return ctx
}

function noiseSource(c) {
  const buf = c.createBuffer(1, c.sampleRate * 2, c.sampleRate)
  const d = buf.getChannelData(0)
  for (let i = 0; i < d.length; i++) d[i] = Math.random() * 2 - 1
  const n = c.createBufferSource()
  n.buffer = buf; n.loop = true
  return n
}

function osc(c, type, freq, gain, dest) {
  const o = c.createOscillator(), g = c.createGain()
  o.type = type; o.frequency.value = freq; g.gain.value = gain
  o.connect(g).connect(dest); o.start()
  return o
}

export function startMachine(kind = "generator") {
  stopMachine()
  const c = audio(), now = c.currentTime
  const master = c.createGain()
  master.gain.setValueAtTime(0, now)
  master.gain.linearRampToValueAtTime(kind === "pump" ? 0.22 : kind === "fan" ? 0.18 : 0.3, now + 1.2)   // gentle start, like spinning up
  master.connect(c.destination)
  const nodes = []

  if (kind === "fan") {
    // ceiling fan: soft airflow, a quiet motor hum, and a gentle pulse as each blade passes
    const air = noiseSource(c), lp = c.createBiquadFilter(), ag = c.createGain()
    lp.type = "lowpass"; lp.frequency.value = 700; ag.gain.value = 0.5
    const pulse = c.createGain(); pulse.gain.value = 0.7; pulse.connect(master)
    air.connect(lp).connect(ag).connect(pulse); air.start(); nodes.push(air)
    nodes.push(osc(c, "sine", 100, 0.05, master), osc(c, "sine", 200, 0.02, master))
    const lfo = c.createOscillator(), depth = c.createGain()
    lfo.frequency.value = 8.5; depth.gain.value = 0.25          // about 170 rpm x 3 blades
    lfo.connect(depth).connect(pulse.gain); lfo.start(); nodes.push(lfo)
  } else if (kind === "pump") {
    const tone = c.createBiquadFilter(); tone.type = "lowpass"; tone.frequency.value = 900; tone.connect(master)
    nodes.push(osc(c, "sawtooth", 50, 0.25, tone), osc(c, "sine", 100, 0.5, tone), osc(c, "sine", 300, 0.08, tone), osc(c, "sine", 1480, 0.012, master))
    const water = noiseSource(c), bp = c.createBiquadFilter(), wg = c.createGain()
    bp.type = "bandpass"; bp.frequency.value = 1200; bp.Q.value = 0.6; wg.gain.value = 0.09
    water.connect(bp).connect(wg).connect(master); water.start(); nodes.push(water)
  } else {
    // body of the sound through a low-pass "engine bay"
    const bay = c.createBiquadFilter(); bay.type = "lowpass"; bay.frequency.value = 520; bay.Q.value = 0.9
    const pulse = c.createGain(); pulse.gain.value = 0.75
    bay.connect(pulse).connect(master)
    nodes.push(osc(c, "sawtooth", 25, 0.45, bay), osc(c, "sawtooth", 50, 0.6, bay), osc(c, "square", 100, 0.12, bay), osc(c, "triangle", 150, 0.1, bay))
    // combustion rhythm: the level pulses at the firing rate
    const lfo = c.createOscillator(), depth = c.createGain()
    lfo.frequency.value = 12.5; depth.gain.value = 0.25
    lfo.connect(depth).connect(pulse.gain); lfo.start(); nodes.push(lfo)
    // intake and exhaust rumble
    const rumble = noiseSource(c), bp = c.createBiquadFilter(), rg = c.createGain()
    bp.type = "bandpass"; bp.frequency.value = 160; bp.Q.value = 0.7; rg.gain.value = 0.55
    rumble.connect(bp).connect(rg).connect(pulse); rumble.start(); nodes.push(rumble)
    // a little mechanical clatter higher up
    const clat = noiseSource(c), hp = c.createBiquadFilter(), cg = c.createGain()
    hp.type = "bandpass"; hp.frequency.value = 2400; hp.Q.value = 1.2; cg.gain.value = 0.035
    clat.connect(hp).connect(cg).connect(pulse); clat.start(); nodes.push(clat)
  }

  engine = {
    stop() {
      const t = c.currentTime
      master.gain.cancelScheduledValues(t)
      master.gain.setValueAtTime(master.gain.value, t)
      master.gain.linearRampToValueAtTime(0, t + 0.6)
      setTimeout(() => { nodes.forEach((n) => { try { n.stop() } catch { /* already stopped */ } }); master.disconnect() }, 700)
    },
  }
}

export function stopMachine() {
  if (engine) { engine.stop(); engine = null }
}

function beep(c, at, freq) {
  const o = c.createOscillator(), g = c.createGain()
  o.type = "square"; o.frequency.value = freq
  g.gain.setValueAtTime(0, at)
  g.gain.linearRampToValueAtTime(0.16, at + 0.01)
  g.gain.setValueAtTime(0.16, at + 0.13)
  g.gain.linearRampToValueAtTime(0, at + 0.15)
  o.connect(g).connect(c.destination); o.start(at); o.stop(at + 0.16)
}

export function startAlarm() {
  if (alarm) return
  const c = audio()
  const ring = () => { const t = c.currentTime + 0.02; beep(c, t, 1046); beep(c, t + 0.22, 1046) }
  ring()
  alarm = setInterval(ring, 1000)
}

export function stopAlarm() {
  if (alarm) { clearInterval(alarm); alarm = null }
}

export function stopAll() {
  stopMachine(); stopAlarm()
}
