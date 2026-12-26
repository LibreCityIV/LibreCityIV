/* FrameTracer (android.surfaceflinger.frame). Export as sf-quality and sf-frames.csv. */
SELECT count(*) clocks, max(ts-clock_value)-min(ts-clock_value) drift,
       min(ts-clock_value) min_ns, max(ts-clock_value) max_ns,
       (SELECT coalesce(sum(abs(value)),0) FROM stats WHERE severity='data_loss') lost
FROM clock_snapshot WHERE clock_name='MONOTONIC';

-- Use the named events. Derived phase tracks and cached deltas can span a reused buffer.
SELECT layer_name, frame_number f, ts+dur ts, name
FROM frame_slice
WHERE layer_name='{layer}' AND dur>=0
  AND name IN ('Queue','AcquireFenceSignaled','Latch','PresentFenceSignaled')
ORDER BY ts;
