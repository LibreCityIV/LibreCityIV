# What should Liberty City feel like?

[Roadmap](RECOMP-PLAN.md) · [Propose a scene](https://github.com/LibreCityIV/LibreCityIV/issues/new?template=scene.yml)

A car still leans into a turn. Traffic still makes a late lane change awkward. A passerby reacts when the car gets too close. The aim is to keep those relationships intact as the lighting, motion and response of the city improve.

## One wet street

Stand under the tracks in Hove Beach just after rain. Step off the curb, walk through a shallow puddle, then turn back onto dry concrete.

| Look for | Keep | Investigate |
| --- | --- | --- |
| Light | The original time of day, contrast and readable faces in shadow | Does a reflection pop out when the camera moves? |
| Water | A footfall and its splash occur together | Does the ripple cross a curb or appear on dry ground? |
| Movement | The same stride, steering feel and recovery time | Does the change delay input or alter collisions? |
| Street life | Traffic, pedestrian reactions and mission triggers | Does the new effect survive a busy street without disturbing them? |

This is a proposed test. The [weather](runtime/weather/) and [motion](runtime/motion/) code includes experiments and probes. Earlier Mac checks used controlled inputs. A trace showing a draw call cannot tell us whether the water looked right on the Fold8.

## How to change one thing

- Write down the original behavior and one visible defect. Keep a stock path and a switch to return to it.
- Reproduce the original twice with camera, weather, time and input held close. If those takes disagree, fix the comparison first.
- Change one variable. Check the scene in motion, then a different neighborhood, a mission and a save/reload. Compare frame intervals and thermal behavior.
- For an engine change, compare decisions before changing the world. Only one path may publish a collision, apply damage or play a sound. Preserve timing, save formats and mission rules.

Keep subjective restyling optional. A well-integrated fix should be hard to notice until someone turns it off.
