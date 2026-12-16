#include "inateck_wallbox/aes_cbc_probe.hpp"
#include <algorithm>
#include <cassert>
#include <cstring>
#include <iostream>

int main() {
  const uint8_t plain[]{0x6b,0xc1,0xbe,0xe2,0x2e,0x40,0x9f,0x96,0xe9,0x3d,0x7e,0x11,0x73,0x93,0x17,0x2a};
  const uint8_t cipher[]{0x76,0x49,0xab,0xac,0x81,0x19,0xb2,0x46,0xce,0xe9,0x8e,0x9b,0x12,0xe9,0x19,0x7d};
  const uint8_t key[]{0x2b,0x7e,0x15,0x16,0x28,0xae,0xd2,0xa6,0xab,0xf7,0x15,0x88,0x09,0xcf,0x4f,0x3c};
  int calls = 0;
  auto backend = [&](bool encrypt, const uint8_t *k, uint8_t *iv, const uint8_t *in, uint8_t *out) {
    ++calls;
    assert(std::equal(key, key+16, k));
    for (int i=0;i<16;++i) assert(iv[i] == i);
    assert(std::equal(encrypt ? plain : cipher, (encrypt ? plain : cipher)+16, in));
    std::copy(encrypt ? cipher : plain, (encrypt ? cipher : plain)+16, out);
    std::memset(iv, 0xee, 16);  // Hardware CBC mutates its IV; next direction needs a fresh copy.
    return true;
  };
  assert(inateck_crypto::aes_cbc_known_answer_test(backend) && calls == 2);
  for (int direction=0;direction<2;++direction) {
    for (int byte=0;byte<16;++byte) {
      assert(!inateck_crypto::aes_cbc_known_answer_test(
        [&](bool encrypt, const uint8_t *k, uint8_t *iv, const uint8_t *in, uint8_t *out) {
          backend(encrypt,k,iv,in,out);
          if (encrypt == bool(direction)) out[byte] ^= 1;
          return true;
        }));
    }
    assert(!inateck_crypto::aes_cbc_known_answer_test(
      [&](bool encrypt, const uint8_t *k, uint8_t *iv, const uint8_t *in, uint8_t *out) {
        backend(encrypt,k,iv,in,out);
        return encrypt != bool(direction);
      }));
  }
  std::cout << "known_answer_contract=passed hardware=not_used\n";
}
