#pragma once

#include "esphome/core/component.h"
#include "esphome/core/preferences.h"
#include "esphome/components/sensor/sensor.h"
#include "esphome/components/text_sensor/text_sensor.h"
#include "esphome/components/binary_sensor/binary_sensor.h"
#include "receiver_protocol.h"
#include "ble_write_gate.h"

namespace esphome::inateck_wallbox_receiver {
class ReceiverComponent : public Component {
 public:
  void setup() override;
  void loop() override;
  void dump_config() override;
  void on_shutdown() override;
  void connected(bool connected);
  void receive(const uint8_t *data, size_t size);
  bool can_poll() const;
  uint32_t start_poll();
  std::vector<uint8_t> poll_frame(uint32_t ticket);
  void finish_poll(uint32_t ticket);
  bool needs_recovery();
  void add_key(uint8_t slot, const std::string &key, const std::string &iv);
  void set_poll_key_slot(uint8_t slot) { poll_key_ = slot; }
  void set_sensor(uint8_t index, sensor::Sensor *sensor) { sensors_[index] = sensor; }
  void set_status(text_sensor::TextSensor *value) { status_ = value; }
  void set_receiver_status(text_sensor::TextSensor *value) { receiver_status_ = value; }
  void set_energy_status(text_sensor::TextSensor *value) { energy_status_ = value; }
  void set_connection(binary_sensor::BinarySensor *value) { connection_ = value; }
  void set_energy_problem(binary_sensor::BinarySensor *value) { energy_problem_ = value; }
  void set_reply_age(sensor::Sensor *value) { reply_age_ = value; }
 protected:
  static bool aes_(bool encrypt, const uint8_t *key, uint8_t *iv,
                   const uint8_t *input, size_t size, uint8_t *output);
  void publish_();
  void save_();
  inateck_receiver::Receiver receiver_{};
  inateck_link::BleWriteGate gate_{};
  std::array<sensor::Sensor *, inateck_receiver::FIELD_COUNT> sensors_{};
  text_sensor::TextSensor *status_{nullptr}, *receiver_status_{nullptr}, *energy_status_{nullptr};
  binary_sensor::BinarySensor *connection_{nullptr}, *energy_problem_{nullptr};
  sensor::Sensor *reply_age_{nullptr};
  ESPPreferenceObject preference_{};
  std::vector<uint8_t> pending_frame_{};
  uint32_t ticket_{0}, connected_at_{0}, last_poll_{0}, last_publish_{0}, last_save_{0};
  uint8_t poll_key_{0}, sequence_{0};
  bool connected_{false}, polled_{false}, aes_ok_{false}, missing_material_{false};
};
}  // namespace esphome::inateck_wallbox_receiver
