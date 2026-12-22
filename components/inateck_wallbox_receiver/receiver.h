#pragma once

#include "esphome/core/component.h"
#include "esphome/core/preferences.h"
#include "esphome/components/sensor/sensor.h"
#include "esphome/components/text_sensor/text_sensor.h"
#include "esphome/components/binary_sensor/binary_sensor.h"
#include "receiver_protocol.h"
#include "ble_write_gate.h"
#include "receiver_credentials.h"
#include "control_bridge.h"
#include "read_cycle.h"
#include "esphome/components/ble_client/ble_client.h"

namespace esphome::inateck_wallbox_receiver {
static constexpr bool HARDWARE_CONTROL_ACCEPTED = false;
class ReceiverComponent;
class ReceiverWriterNode final : public ble_client::BLEClientNode {
 public:
  ReceiverComponent *owner{nullptr};
  void gattc_event_handler(esp_gattc_cb_event_t event, esp_gatt_if_t iface, esp_ble_gattc_cb_param_t *param) override;
};
class ReceiverComponent : public Component, public inateck_wallbox::ControlTransport {
 public:
  void setup() override;
  void loop() override;
  void dump_config() override;
  void on_shutdown() override;
  void connected(bool connected);
  void attach_writer(ble_client::BLEClient *parent) { writer_node_.owner = this; parent->register_ble_node(&writer_node_); }
  void gatt_event(esp_gattc_cb_event_t event, esp_gatt_if_t iface, esp_ble_gattc_cb_param_t *param);
  uint32_t now() const override;
  inateck_wallbox::ControlSnapshot snapshot() const override;
  std::vector<uint8_t> command(inateck_wallbox::ChargeAction action, uint8_t amps, uint8_t sequence) override;
  std::vector<uint8_t> query(uint8_t sequence) override;
  bool write(const std::vector<uint8_t> &frame, uint32_t ticket, uint32_t generation) override;
  void abandon_query(uint8_t sequence) override { receiver_.abandon_read(sequence); }
  inateck_wallbox::BridgeReply control_request(const std::string &operation, const std::string &id, const std::string &target, const std::string &boot, const std::string &action, int amps) {
    return control_.request(operation, id, target, boot, action, amps);
  }
  const std::string &control_boot() const { return control_.boot(); }
  bool hardware_accepted() const { return HARDWARE_CONTROL_ACCEPTED; }

  void receive(const uint8_t *data, size_t size);
  bool can_poll() const;
  uint32_t start_poll();
  std::vector<uint8_t> poll_frame(uint32_t ticket);
  void finish_poll(uint32_t ticket, bool success = true);
  bool needs_recovery();
  const char *provision(const std::string &operation, const std::string &transaction,
                        const std::string &target, const std::string &material);
  bool network_configured() const { return credentials_.mask != 0; }
  const std::string &target_mac() const { return target_mac_; }
  void set_target_mac(const std::string &value) { target_mac_ = value; }
  void add_key(uint8_t slot, const std::string &key, const std::string &iv);
  void set_poll_key_slot(uint8_t slot) { poll_key_ = configured_poll_key_ = slot; }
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
  void log_diagnostics_();
  static void count_(uint32_t &value) { if (value != UINT32_MAX) ++value; }
  void apply_credentials_();
  bool persist_credentials_(const inateck_receiver::Credentials &record);
  inateck_receiver::Credentials credentials_{};
  std::string target_mac_{};
  uint8_t target_bytes_[6]{};
  bool credentials_changed_{false}, credentials_storage_error_{false};
  inateck_receiver::Receiver receiver_{};
  inateck_wallbox::ReadCycle read_cycle_{};
  inateck_link::BleWriteGate gate_{};
  // Compile-time release lock. No YAML/RPC/HA option can enable real controls.
  inateck_wallbox::ControlBridge control_{gate_, *this, inateck_wallbox::ControlPolicy{}, HARDWARE_CONTROL_ACCEPTED};
  ReceiverWriterNode writer_node_{};
  uint16_t writer_handle_{0}, writer_connection_{0};
  uint32_t writer_ticket_{0}, writer_generation_{0}, connection_generation_{0};
  bool writer_control_{false};
  std::array<sensor::Sensor *, inateck_receiver::FIELD_COUNT> sensors_{};
  text_sensor::TextSensor *status_{nullptr}, *receiver_status_{nullptr}, *energy_status_{nullptr};
  binary_sensor::BinarySensor *connection_{nullptr}, *energy_problem_{nullptr};
  sensor::Sensor *reply_age_{nullptr};
  ESPPreferenceObject preference_{};
  std::vector<uint8_t> pending_frame_{};
  uint32_t ticket_{0}, last_publish_{0}, last_save_{0};
  uint32_t last_diagnostics_{0}, connections_{0}, disconnects_{0}, writes_{0},
           command_writes_{0}, write_failures_{0}, write_timeouts_{0},
           acknowledgements_{0}, read_replies_{0}, metadata_replies_{0}, info_replies_{0};
  uint8_t poll_key_{0}, configured_poll_key_{0}, sequence_{0}, extra_sequence_{0};
  bool connected_{false}, aes_ok_{false}, missing_material_{false};
};
}  // namespace esphome::inateck_wallbox_receiver
