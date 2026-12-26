// Sound/effect events have simulation time. Never use a rendered frame as
// the source of a cue. There are no events at the start/end of these loops.
export function crossed(events, length, from, to) {
  if (!(to > from && from >= 0 && length > 0) || to - from > length) return []
  const result = []
  for (let loop = Math.floor(from / length); loop <= Math.floor(to / length); ++loop) {
    for (const event of events) {
      const t = loop * length + event.tick
      if (t > from && t <= to) result.push({ event, at: t })
    }
  }
  return result
}

// Repeat the preceding 30 Hz image once, then catch up. The motion, clock,
// sound and all event times in the source clip are unchanged.
export function displayTick(time, experiment, center, hz) {
  if (!experiment) return Math.floor(time)
  const stride = hz / 30
  const tick = stride * Math.floor(time / stride)
  const hold = stride * Math.floor(center / stride)
  return tick === hold ? Math.max(0, tick - stride) : tick
}
