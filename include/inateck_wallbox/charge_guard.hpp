#pragma once
#include <cstdint>

// Transport-free state logic. No keys, I/O or device-specific identifiers.
namespace inateck_wallbox {
inline int charge_guard(bool start, bool connected, bool busy, uint8_t state,
                             uint32_t now, uint32_t work_seen, uint32_t setting_seen,
                             uint32_t alarms_seen, uint32_t max_age,
                             bool setting_allowed, bool blocking_alarm) {
  if (!connected) return 1;
  if (busy) return 2;
  if (work_seen == 0 || setting_seen == 0 || alarms_seen == 0 ||
      uint32_t(now - work_seen) > max_age || uint32_t(now - setting_seen) > max_age ||
      uint32_t(now - alarms_seen) > max_age || !setting_allowed) return 3;
  if (state == 0) return 4;
  if (state == 2 || state == 7 || state > 7) return 5;
  if (start && blocking_alarm) return 6;
  if (start && state == 4) return 10;
  if (!start && state == 5) return 11;
  if (start && (state == 1 || state == 3 || state == 5)) return 0;
  if (!start && (state == 3 || state == 4)) return 0;
  return 7;
}
}  // namespace inateck_wallbox
