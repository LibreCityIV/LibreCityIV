import { strict as assert } from 'node:assert'
import { readFileSync } from 'node:fs'
import { crossed, displayTick } from './timeline.mjs'

const clips = JSON.parse(readFileSync(0, 'utf8'))
let checks = 0
for (const [name, clip] of Object.entries(clips)) {
  if (!clip.frames) continue
  const { events, frames } = clip
  const duration = frames.length - 1
  const ids = events.map(e => e.tick)
  assert(ids.every(t => t > 0 && t < duration))
  assert.deepEqual(ids, [...ids].sort((a,b) => a - b))
  const target = Array.from({length: 4}, (_, n) => ids.map(t => n * duration + t)).flat()
  for (const schedule of [[1], [2], [4], [3,0,1,7,0,13,2], [8,2,7,33]]) {
    let n=0, now=0
    const got = []
    while (now < 4*duration) {
      const next = Math.min(4*duration, now+schedule[n++ % schedule.length])
      got.push(...crossed(events, duration, now, next).map(e => e.at))
      now = next
    }
    assert.deepEqual(got, target, name)
    ++checks
  }
  assert.deepEqual(crossed(events, duration, 4, 3), [])
  assert.deepEqual(crossed(events, duration, 0, duration+1), [])
  if (name.startsWith('reaction')) {
    const aligned=clips['fight'+(Number(name.slice(8))*2+1)]
    assert.deepEqual(events, aligned.events)
    assert.equal(frames.length, aligned.frames.length)
    assert.notDeepEqual(frames, aligned.frames)
  }
  if (name.startsWith('fight') && Number(name.slice(5)) % 2) {
    const orig = clips['fight'+(Number(name.slice(5))-1)]
    assert.deepEqual(events.map(e => [e.tick,e.type]), orig.events.map(e => [e.tick,e.type]))
    for (const row of frames) for (const body of row) assert.equal(body.length,57)
  }
}
assert.equal(displayTick(90,true,90,120),84)
assert.equal(displayTick(90,false,90,120),90)
assert.equal(displayTick(92,true,90,120),92)
assert.deepEqual(clips.step0.events,clips.step1.events)
assert.deepEqual(clips.step1.events.map(c => c.type), ['dry','wet','dry'])
assert.deepEqual(clips.step5.events.map(c => c.type), ['dry','dry','dry'])
assert.deepEqual(clips.fight7.events.map(c => c.type), ['swing','swing','body'])
assert.deepEqual(clips.fight5.events.map(c => c.type), ['swing'])
assert.deepEqual(clips.fight11.events,[])
assert.deepEqual(clips.board2.events.map(c => c.type), ['break','land'])
assert.equal(clips.board2.frames.findIndex(row => row[4]),103)
assert.equal(clips.board3.frames.findIndex(row => row[4]),-1)
console.log(checks, 'clip schedules over four loops, no lost or duplicate cues')
