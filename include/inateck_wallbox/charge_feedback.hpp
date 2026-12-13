#pragma once
#include <cstdint>

// Transport-free predicates from the examined firmware. A matching SET reply
// alone never establishes the requested C300 state or physical power draw.
namespace inateck_wallbox {
// The caller must first validate a nonempty SET reply; this only matches intent.
inline bool charge_ack_matches(bool pending, uint32_t sent_at,
                               uint8_t received_sequence, uint8_t expected_sequence) {
  return pending && sent_at != 0 && received_sequence == expected_sequence;
}

inline bool charge_state_after_send(bool start, bool connected, uint8_t state,
                                    uint32_t sent_at, uint32_t work_seen) {
  return connected && sent_at != 0 && work_seen != 0 &&
         int32_t(work_seen - sent_at) > 0 && state == (start ? 4 : 5);
}

inline bool charge_wait_complete(bool start, bool connected, int ack, uint8_t state,
                                 uint32_t sent_at, uint32_t work_seen) {
  return !connected || ack > 0 ||
         charge_state_after_send(start, connected, state, sent_at, work_seen);
}

inline bool charge_confirmed(bool start, bool connected, int ack, uint8_t state,
                             uint32_t sent_at, uint32_t work_seen) {
  return charge_state_after_send(start, connected, state, sent_at, work_seen) && ack <= 0;
}
}  // namespace inateck_wallbox
