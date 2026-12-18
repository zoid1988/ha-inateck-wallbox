#include "receiver.h"
#include "esphome/core/hal.h"
#include "esphome/core/helpers.h"
#include "esphome/core/log.h"
#include "aes/esp_aes.h"
#include "aes_cbc_probe.h"
#include <cmath>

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
  publish_();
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
  connected_ = value;
  connected_at_ = millis();
  receiver_.connected(value);
  if (value) gate_.connected(); else gate_.disconnected();
  pending_frame_.clear(); ticket_ = 0; polled_ = false; missing_material_ = false;
  publish_();
}

bool ReceiverComponent::can_poll() const {
  const uint32_t now = millis();
  return aes_ok_ && connected_ && receiver_.has_key(poll_key_) &&
         !gate_.busy() && !gate_.quarantined() && uint32_t(now - connected_at_) >= 3000 &&
         (!polled_ || uint32_t(now - last_poll_) >= 20000);
}

uint32_t ReceiverComponent::start_poll() {
  if (!can_poll()) return 0;
  const uint32_t now = millis();
  const uint32_t ticket = gate_.begin(now);
  if (!ticket) return 0;
  pending_frame_ = receiver_.request(poll_key_, ++sequence_, uint16_t(random_uint32()), now, aes_);
  if (pending_frame_.empty()) { gate_.complete(ticket, now); return 0; }
  ticket_ = ticket; last_poll_ = now; polled_ = true;
  return ticket;
}

std::vector<uint8_t> ReceiverComponent::poll_frame(uint32_t ticket) {
  gate_.expire(millis());
  return ticket == ticket_ && gate_.owns(ticket) ? pending_frame_ : std::vector<uint8_t>{};
}
void ReceiverComponent::finish_poll(uint32_t ticket) {
  if (gate_.complete(ticket, millis()) && ticket == ticket_) pending_frame_.clear();
}
bool ReceiverComponent::needs_recovery() {
  gate_.expire(millis());
  const bool needed = gate_.take_recovery_request();
  if (needed) { receiver_.connected(false); pending_frame_.clear(); publish_(); }
  return needed;
}
void ReceiverComponent::receive(const uint8_t *data, size_t size) {
  if (!aes_ok_ || gate_.quarantined()) return;
  const auto result = receiver_.accept(data, size, millis(), aes_);
  if (result == inateck_receiver::Result::MISSING_KEY) missing_material_ = true;
  if (result == inateck_receiver::Result::ACCEPTED) { missing_material_ = false; gate_.valid_frame(millis()); }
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
    !receiver_.has_key(poll_key_) ? "keys_required" : missing_material_ ? "missing_decryption_key" : gate_.quarantined() ? "write_timeout" :
    !connected_ ? "disconnected" : !receiver_.has_reply() ? "waiting_for_data" :
    receiver_.reply_age(now) > inateck_receiver::Receiver::FRESH_MS ? "stale" : "receiving");
  last_publish_ = now;
}
void ReceiverComponent::save_() {
  if (receiver_.dirty && preference_.save(&receiver_.energy)) { receiver_.dirty = false; last_save_ = millis(); }
}
void ReceiverComponent::loop() {
  const uint32_t now = millis();
  gate_.expire(now);
  if (uint32_t(now - last_publish_) >= 5000) publish_();
  if (uint32_t(now - last_save_) >= 60000) save_();
}
void ReceiverComponent::on_shutdown() { save_(); }
}  // namespace esphome::inateck_wallbox_receiver
