#pragma once
#include <cstdint>

// Transport-free state logic. No keys, I/O or device-specific identifiers.
// record[4]: low 63 bits are the epoch count; high bit latches an untrusted
// forward jump. This preserves the existing five-word checkpoint and totals.
namespace inateck_wallbox {
inline int energy_step(uint64_t *s, uint32_t *clock,
    uint32_t wh, uint32_t seconds, uint32_t now, uint8_t status,
    uint32_t new_session_hint) {
  constexpr uint64_t magic = 0x494E415445434B31ULL;
  constexpr uint64_t untrusted = uint64_t(1) << 63;
  // Published state: version, total Wh, trusted raw Wh, duration, epoch/quality.
  if (s[0] != magic) {
    s[0] = magic; s[1] = 0; s[2] = wh; s[3] = seconds; s[4] = 0;
    clock[0] = 1; clock[1] = now; clock[2] = seconds; clock[3] = 0;
    return 1;  // Begin at the first observed baseline, without inventing a historical total.
  }
  // This 22-kW model cannot accumulate more than this deliberately loose bound.
  if (uint64_t(wh) > (uint64_t(seconds) * 25000ULL / 3600ULL) + 100ULL) return 0;
  const bool hinted = new_session_hint != 0 && uint32_t(now - new_session_hint) <= 120000;
  const bool hint_matches = hinted && status == 4 &&
    (uint64_t(seconds) < s[3] || uint64_t(wh) < s[2]) &&
    uint64_t(seconds) <= s[3] && uint64_t(wh) <= s[2];
  const bool zero_reset = seconds == 0 && wh == 0 &&
    (s[2] != 0 || s[3] != 0 || ((s[4] & untrusted) && status == 0));
  const bool hinted_zero_start = (s[4] & untrusted) && hinted && status == 4 && wh == 0;
  const bool lower = uint64_t(wh) < s[2] || uint64_t(seconds) < s[3];
  bool confirmed_reset = zero_reset || hint_matches || hinted_zero_start;
  if (lower && !confirmed_reset) {
    // Small backwards steps are delayed replies, not a new charging session.
    if (uint64_t(seconds) + 10 >= s[3] || uint64_t(wh) > s[2]) return 0;
    // Across a device/ESP restart the first new frame can already be non-zero.
    // Require two consistent lower-counter observations separated by >=3 seconds.
    if (!clock[3]) {
      clock[3] = 1; clock[4] = wh; clock[5] = seconds; clock[6] = now;
      return 6;
    }
    const uint32_t elapsed = uint32_t(now - clock[6]);
    if (elapsed < 3000) return 6;
    if (wh < clock[4] || seconds < clock[5] || seconds > clock[5] + elapsed / 1000U + 10U) {
      clock[4] = wh; clock[5] = seconds; clock[6] = now;
      return 6;
    }
    confirmed_reset = true;
  }
  if (confirmed_reset) {
    if (s[1] > UINT64_MAX - wh) return 0;
    s[1] += wh; s[2] = wh; s[3] = seconds;
    s[4] = ((s[4] & ~untrusted) + 1) & ~untrusted;
    clock[0] = 1; clock[1] = now; clock[2] = seconds; clock[3] = 0;
    return 3;
  }
  // Reject an old high-duration packet delivered after the new epoch began.
  if (clock[0] && uint64_t(seconds) > uint64_t(clock[2]) + uint32_t(now - clock[1]) / 1000U + 2U)
    return 0;
  const uint64_t delta = uint64_t(wh) - s[2];
  // Bound progress between accepted *device* durations, not arrival times.
  // 25 kW exceeds this examined 22-kW model; 20 Wh allows rounding/jitter.
  // A stopped summary may include already counted phases: never add that
  // unexplained jump or guess its offset. Hold until an observed new epoch.
  const uint64_t duration_delta = uint64_t(seconds) - s[3];
  if ((s[4] & untrusted) || delta > duration_delta * 25000ULL / 3600ULL + 20ULL) {
    s[4] |= untrusted;
    return 7;  // Last trusted total retained; explicitly incomplete/uncertain.
  }
  if (s[1] > UINT64_MAX - delta) return 0;
  s[1] += delta; s[2] = wh; s[3] = seconds; clock[3] = 0;
  // Rebase occasionally so the uint32 millis rollover cannot invalidate a long-lived epoch.
  if (!clock[0] || uint32_t(now - clock[1]) >= 3600000U) {
    clock[0] = 1; clock[1] = now; clock[2] = seconds;
  }
  return delta ? 2 : 4;
}
}  // namespace inateck_wallbox
