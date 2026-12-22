#include "receiver.h"
#include "esphome/core/hal.h"
#include "esphome/core/helpers.h"
#include "esphome/core/log.h"
#include "aes/esp_aes.h"
#include "aes_cbc_probe.h"
#include <cmath>
#include "nvs.h"
#include "esp_heap_caps.h"
#include "esp_system.h"

namespace esphome::inateck_wallbox_receiver {
static const char *const TAG = "inateck_receiver";

bool ReceiverComponent::aes_(bool encrypt, const uint8_t *key, uint8_t *iv,
    const uint8_t *input, size_t size, uint8_t *output) {
  esp_aes_context context;
  esp_aes_init(&context);
  int result = esp_aes_setkey(&context, key, 128);
  if (!result) result = esp_aes_crypt_cbc(&context, encrypt ? ESP_AES_ENCRYPT : ESP_AES_DECRYPT,
                                         size, iv, input, output);
  esp_aes_free(&context);
  return result == 0;
}

void ReceiverComponent::setup() {
  static_assert(sizeof(inateck_receiver::EnergyRecord) == 48);
  preference_ = global_preferences->make_preference<inateck_receiver::EnergyRecord>(0x494E5201, true);
  inateck_receiver::EnergyRecord checkpoint{};
  if (preference_.load(&checkpoint)) receiver_.restore(checkpoint);
  aes_ok_ = inateck_crypto::aes_cbc_known_answer_test(
      [](bool encrypt, const uint8_t *key, uint8_t *iv, const uint8_t *input, uint8_t *output) {
        return aes_(encrypt, key, iv, input, 16, output);
      });
  if (!aes_ok_) mark_failed();
  if (!inateck_receiver::decode_hex(target_mac_, target_bytes_, 6)) {
    mark_failed();
    aes_ok_ = false;
  }
  nvs_handle_t handle;
  const auto opened = nvs_open("inateck_keys", NVS_READONLY, &handle);
  if (opened == ESP_OK) {
    inateck_receiver::Credentials stored{};
    size_t size = sizeof(stored);
    const auto loaded = nvs_get_blob(handle, "v1", &stored, &size);
    nvs_close(handle);
    if (loaded == ESP_OK && size == sizeof(stored) &&
        inateck_receiver::valid_credentials(stored, target_bytes_)) {
      credentials_ = stored;
      apply_credentials_();
    } else if (loaded != ESP_ERR_NVS_NOT_FOUND) credentials_storage_error_ = true;
  } else if (opened != ESP_ERR_NVS_NOT_FOUND) credentials_storage_error_ = true;
  char boot[33];
  for (size_t i = 0; i < 4; ++i) snprintf(boot + i*8, 9, "%08x", unsigned(random_uint32()));
  control_.identity(target_mac_, boot);
  ESP_LOGI(TAG, "diag boot reset=%u controls_locked=%u", unsigned(esp_reset_reason()), !HARDWARE_CONTROL_ACCEPTED);
  publish_();
}

void ReceiverComponent::apply_credentials_() {
  receiver_.clear_network_keys();
  for (uint8_t i = 0; i < 8; ++i)
    if (credentials_.mask & (1U << i))
      receiver_.set_key(16+i, credentials_.material[i], credentials_.material[i]+16);
  poll_key_ = credentials_.mask ? credentials_.poll : configured_poll_key_;
}
bool ReceiverComponent::persist_credentials_(const inateck_receiver::Credentials &record) {
  nvs_handle_t handle;
  if (nvs_open("inateck_keys", NVS_READWRITE, &handle) != ESP_OK) return false;
  auto result = nvs_set_blob(handle, "v1", &record, sizeof(record));
  if (result == ESP_OK) result = nvs_commit(handle);
  nvs_close(handle);
  return result == ESP_OK;
}
const char *ReceiverComponent::provision(const std::string &operation, const std::string &transaction,
                                       const std::string &target, const std::string &material) {
  const auto result = inateck_receiver::provision(credentials_, target_bytes_, operation,
      transaction, target, material, gate_.busy() || control_.busy() || writer_ticket_,
      [this](const inateck_receiver::Credentials &record) { return persist_credentials_(record); });
  if (!std::strcmp(result, "stored") || !std::strcmp(result, "erased")) {
    apply_credentials_();
    credentials_storage_error_ = false;
    if (connected_) count_(disconnects_);
    receiver_.connected(false); connected_ = false; gate_.disconnected();
    read_cycle_.connection(false, millis());
    pending_frame_.clear(); ticket_ = 0; missing_material_ = false;
    credentials_changed_ = true;
    publish_();
  } else if (!std::strcmp(result, "storage_error")) credentials_storage_error_ = true;
  if (!std::strcmp(result, "inspected") && credentials_storage_error_) return "storage_error";
  return result;
}

void ReceiverComponent::dump_config() {
  ESP_LOGCONFIG(TAG, "Inateck read-only receiver; owner-supplied keys only");
  ESP_LOGCONFIG(TAG, "AES self-test: %s; polling material: %s",
                aes_ok_ ? "passed" : "failed", receiver_.has_key(poll_key_) ? "configured" : "missing");
}

void ReceiverComponent::add_key(uint8_t slot, const std::string &key, const std::string &iv) {
  uint8_t k[16], v[16];
  const auto nibble = [](char c) -> uint8_t { return c <= '9' ? c - '0' : (c | 32) - 'a' + 10; };
  for (size_t i = 0; i < 16; ++i) {
    k[i] = nibble(key[i * 2]) * 16 + nibble(key[i * 2 + 1]);
    v[i] = nibble(iv[i * 2]) * 16 + nibble(iv[i * 2 + 1]);
  }
  receiver_.set_key(slot, k, v);
}

void ReceiverComponent::connected(bool value) {
  if (value && !connected_) count_(connections_);
  if (!value && connected_) count_(disconnects_);
  if (value && !connected_) {
    if (++connection_generation_ == 0) { mark_failed(); value = false; }
  }
  connected_ = value;
  read_cycle_.connection(value, millis());
  receiver_.connected(value, connection_generation_);
  if (value) gate_.connected(); else gate_.disconnected();
  control_.connection(value, connection_generation_);
  writer_ticket_ = 0;
  pending_frame_.clear(); ticket_ = 0; missing_material_ = false;
  publish_();
}

bool ReceiverComponent::can_poll() const {
  const uint32_t now = millis();
  return !control_.busy() && !writer_ticket_ && aes_ok_ && !credentials_storage_error_ && connected_ && receiver_.has_key(poll_key_) &&
         !gate_.busy() && !gate_.quarantined() && read_cycle_.next(now) != inateck_wallbox::ReadKind::NONE;
}

uint32_t ReceiverComponent::start_poll() {
  if (!can_poll()) return 0;
  const uint32_t now = millis();
  const auto kind = read_cycle_.next(now);
  if (kind == inateck_wallbox::ReadKind::NONE) return 0;
  const uint32_t ticket = gate_.begin(now);
  if (!ticket) return 0;
  const bool telemetry = kind == inateck_wallbox::ReadKind::TELEMETRY;
  const auto sequence = uint8_t(telemetry ? sequence_++ % 4 : 28 + (extra_sequence_++ % 4));
  if (kind == inateck_wallbox::ReadKind::DEVICE_INFO)
    pending_frame_ = receiver_.info_request(poll_key_, sequence, uint16_t(random_uint32()), now, aes_);
  else if (kind == inateck_wallbox::ReadKind::METADATA)
    pending_frame_ = receiver_.metadata_request(poll_key_, sequence, uint16_t(random_uint32()), now, aes_);
  else
    pending_frame_ = receiver_.request(poll_key_, sequence, uint16_t(random_uint32()), now, aes_);
  if (pending_frame_.empty()) { gate_.complete(ticket, now); return 0; }
  if (!read_cycle_.sent(kind, sequence, now)) {
    receiver_.abandon_read(sequence); pending_frame_.clear(); gate_.complete(ticket, now); return 0;
  }
  ticket_ = ticket;
  return ticket;
}

std::vector<uint8_t> ReceiverComponent::poll_frame(uint32_t ticket) {
  gate_.expire(millis());
  return ticket == ticket_ && gate_.owns(ticket) ? pending_frame_ : std::vector<uint8_t>{};
}
void ReceiverComponent::finish_poll(uint32_t ticket, bool success) {
  if (gate_.complete(ticket, millis()) && ticket == ticket_) {
    if (!success && pending_frame_.size() > 3) receiver_.abandon_read(pending_frame_[3]);
    pending_frame_.clear();
  }
}
bool ReceiverComponent::needs_recovery() {
  gate_.expire(millis());
  const bool timed_out = gate_.take_recovery_request();
  if (timed_out) count_(write_timeouts_);
  const bool needed = timed_out || credentials_changed_;
  credentials_changed_ = false;
  if (needed) {
    if (connected_) count_(disconnects_);
    connected_ = false; receiver_.connected(false); pending_frame_.clear(); publish_();
    read_cycle_.connection(false, millis());
  }
  return needed;
}
void ReceiverComponent::receive(const uint8_t *data, size_t size) {
  if (!aes_ok_ || credentials_storage_error_ || gate_.quarantined()) return;
  const auto received_at = millis();
  const auto result = receiver_.accept(data, size, received_at, aes_);
  if (result == inateck_receiver::Result::MISSING_KEY) missing_material_ = true;
  if (result == inateck_receiver::Result::ACCEPTED || result == inateck_receiver::Result::METADATA_REPLY ||
      result == inateck_receiver::Result::DEVICE_INFO_REPLY) {
    missing_material_ = false; gate_.valid_frame(received_at);
  }
  if (result == inateck_receiver::Result::METADATA_REPLY) count_(metadata_replies_);
  if (result == inateck_receiver::Result::DEVICE_INFO_REPLY) count_(info_replies_);
  if (result == inateck_receiver::Result::CONTROL_ACK) {
    count_(acknowledgements_);
    control_.ack(connection_generation_, receiver_.ack.sequence, receiver_.ack.result);
  }
  if (result == inateck_receiver::Result::ACCEPTED && receiver_.last_is_read_reply) {
    count_(read_replies_);
    read_cycle_.telemetry_reply(receiver_.read_reply.sequence, received_at);
    inateck_wallbox::ControlFeedback feedback{};
    const auto mask = receiver_.read_reply.mask;
    auto sample = [&](inateck_receiver::Field field) {
      const auto &v = receiver_.reading(field);
      return inateck_wallbox::ControlSample{uint32_t(v.value), v.seen, connection_generation_, bool(mask & (1U << field)) && v.valid};
    };
    feedback.work = sample(inateck_receiver::STATUS); feedback.work.valid &= receiver_.read_reply.has_work; feedback.power_w = sample(inateck_receiver::POWER); feedback.limit = sample(inateck_receiver::LIMIT);
    control_.read_reply(connection_generation_, receiver_.read_reply.sequence, feedback);
  }
  publish_();
}
void ReceiverComponent::publish_() {
  const uint32_t now = millis();
  static const char *const labels[] = {"Ladestecker nicht eingesteckt", "Ladestecker eingesteckt",
    "Störung", "Wartet auf Ladung", "Lädt", "Ladung pausiert", "Ladung abgeschlossen", "Ladefehler"};
  for (uint8_t i = 1; i < inateck_receiver::FIELD_COUNT; ++i)
    if (sensors_[i]) sensors_[i]->publish_state(receiver_.available(inateck_receiver::Field(i), now) ? receiver_.value(inateck_receiver::Field(i)) : NAN);
  if (status_) status_->publish_state(receiver_.available(inateck_receiver::STATUS, now) ? labels[uint8_t(receiver_.value(inateck_receiver::STATUS))] : "unavailable");
  if (connection_) connection_->publish_state(connected_ && !gate_.quarantined());
  if (reply_age_) reply_age_->publish_state(receiver_.has_reply() ? receiver_.reply_age(now) / 1000.0f : NAN);
  const bool recorded = receiver_.energy.words[0] == 0x494E415445434B31ULL;
  if (energy_problem_ && recorded) energy_problem_->publish_state(receiver_.energy_problem());
  if (energy_status_) energy_status_->publish_state(!recorded ? "waiting_for_energy" : receiver_.energy_blocked() ? "uncertain_jump" : receiver_.energy_problem() ? "history_incomplete" : "observed_progress_only");
  if (receiver_status_) receiver_status_->publish_state(!aes_ok_ ? "aes_error" :
    credentials_storage_error_ ? "credential_storage_error" : !receiver_.has_key(poll_key_) ? "keys_required" : missing_material_ ? "missing_decryption_key" : gate_.quarantined() ? "write_timeout" :
    !connected_ ? "disconnected" : !receiver_.has_reply() ? "waiting_for_data" :
    receiver_.reply_age(now) > inateck_receiver::Receiver::FRESH_MS ? "stale" : "receiving");
  last_publish_ = now;
}
void ReceiverComponent::save_() {
  if (receiver_.dirty && preference_.save(&receiver_.energy)) { receiver_.dirty = false; last_save_ = millis(); }
}
void ReceiverComponent::log_diagnostics_() {
  const auto status = control_.diagnostic_state();
  const auto health = receiver_.evidence_health(millis());
  const auto caps = MALLOC_CAP_INTERNAL | MALLOC_CAP_8BIT;
  // Fixed fields only: no frames, credentials, names, MACs or request/boot IDs.
  ESP_LOGI(TAG, "diag t=%u gen=%u link=%u busy=%u quarantine=%u phase=%s reason=%s missing=%u stale=%u unsupported=%u",
    unsigned(millis()), unsigned(connection_generation_), connected_, gate_.busy(), gate_.quarantined(), status.phase, status.reason,
    health.missing, health.stale, health.unsupported);
  ESP_LOGI(TAG, "diag conn=%u loss=%u writes=%u commands=%u failed=%u timeouts=%u ack=%u reads=%u metadata=%u info=%u accepted=%u rejected=%u missing_keys=%u heap=%u block=%u min_heap=%u",
    unsigned(connections_), unsigned(disconnects_), unsigned(writes_), unsigned(command_writes_),
    unsigned(write_failures_), unsigned(write_timeouts_), unsigned(acknowledgements_), unsigned(read_replies_), unsigned(metadata_replies_), unsigned(info_replies_),
    unsigned(receiver_.accepted), unsigned(receiver_.rejected), unsigned(receiver_.missing_keys),
    unsigned(heap_caps_get_free_size(caps)), unsigned(heap_caps_get_largest_free_block(caps)),
    unsigned(heap_caps_get_minimum_free_size(caps)));
  last_diagnostics_ = millis();
}
void ReceiverComponent::loop() {
  const uint32_t now = millis();
  gate_.expire(now);
  control_.loop();
  if (needs_recovery() && writer_node_.parent()) writer_node_.parent()->disconnect();
  if (can_poll()) {
    const auto ticket = start_poll();
    const auto frame = poll_frame(ticket);
    if (ticket && !frame.empty()) {
      writer_control_ = false;
      if (!write(frame, ticket, connection_generation_)) finish_poll(ticket, false);
    }
  }
  if (uint32_t(now - last_publish_) >= 5000) publish_();
  if (uint32_t(now - last_save_) >= 60000) save_();
  if (uint32_t(now - last_diagnostics_) >= 30000) log_diagnostics_();
}
void ReceiverComponent::on_shutdown() { save_(); }
}  // namespace esphome::inateck_wallbox_receiver

namespace esphome::inateck_wallbox_receiver {
void ReceiverWriterNode::gattc_event_handler(esp_gattc_cb_event_t event, esp_gatt_if_t iface, esp_ble_gattc_cb_param_t *param) {
  if (owner) owner->gatt_event(event, iface, param);
}
uint32_t ReceiverComponent::now() const { return millis(); }
inateck_wallbox::ControlSnapshot ReceiverComponent::snapshot() const {
  return receiver_.control_snapshot();
}
std::vector<uint8_t> ReceiverComponent::command(inateck_wallbox::ChargeAction action, uint8_t amps, uint8_t sequence) {
  return receiver_.control_request(action == inateck_wallbox::ChargeAction::SET_CURRENT,
      action == inateck_wallbox::ChargeAction::SET_CURRENT ? amps : uint8_t(action == inateck_wallbox::ChargeAction::START),
      poll_key_, sequence, uint16_t(random_uint32()), aes_);
}
std::vector<uint8_t> ReceiverComponent::query(uint8_t sequence) {
  return receiver_.request(poll_key_, sequence, uint16_t(random_uint32()), millis(), aes_);
}
bool ReceiverComponent::write(const std::vector<uint8_t> &frame, uint32_t ticket, uint32_t generation) {
  auto *parent = writer_node_.parent();
  if (!parent || !writer_handle_ || !connected_ || writer_ticket_ || frame.empty() ||
      generation != connection_generation_ || !gate_.owns(ticket)) return false;
  writer_ticket_ = ticket; writer_generation_ = generation; writer_connection_ = parent->get_conn_id();
  writer_control_ = control_.busy();
  const auto result = esp_ble_gattc_write_char(parent->get_gattc_if(), parent->get_conn_id(),
      writer_handle_, frame.size(), const_cast<uint8_t *>(frame.data()), ESP_GATT_WRITE_TYPE_RSP, ESP_GATT_AUTH_REQ_NONE);
  if (result != ESP_OK) { count_(write_failures_); writer_ticket_ = 0; return false; }
  count_(writes_); if (writer_control_ && frame.size() > 3 && frame[3] >= 4 && frame[3] <= 27) count_(command_writes_);
  return true;
}
void ReceiverComponent::gatt_event(esp_gattc_cb_event_t event, esp_gatt_if_t iface, esp_ble_gattc_cb_param_t *param) {
  auto *parent = writer_node_.parent();
  if (!parent) return;
  if (event == ESP_GATTC_SEARCH_CMPL_EVT && param->search_cmpl.status == ESP_GATT_OK && param->search_cmpl.conn_id == parent->get_conn_id()) {
    auto *characteristic = parent->get_characteristic(esp32_ble_tracker::ESPBTUUID::from_uint16(0xFFE0), esp32_ble_tracker::ESPBTUUID::from_uint16(0xFFE1));
    writer_handle_ = characteristic ? characteristic->handle : 0;
    writer_node_.node_state = esp32_ble_tracker::ClientState::ESTABLISHED;
    connected(writer_handle_ != 0);
  } else if (event == ESP_GATTC_CLOSE_EVT) {
    writer_handle_ = 0; connected(false);
  } else if (event == ESP_GATTC_WRITE_CHAR_EVT && writer_ticket_ && param->write.handle == writer_handle_ &&
             param->write.conn_id == writer_connection_ && writer_generation_ == connection_generation_) {
    const auto ticket = writer_ticket_; const bool control = writer_control_; writer_ticket_ = 0;
    if (param->write.status != ESP_GATT_OK) count_(write_failures_);
    if (control) control_.write_result(ticket, connection_generation_, param->write.status == ESP_GATT_OK);
    else finish_poll(ticket, param->write.status == ESP_GATT_OK);
  }
}
}  // namespace esphome::inateck_wallbox_receiver
