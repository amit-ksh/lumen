#include <assert.h>
#include <stdio.h>
#include <openssl/crypto.h>
#include <openssl/opensslv.h>
#include <zlib.h>
#include <zstd.h>

#ifdef NDEBUG
#error "Compiler verification requires assertions"
#endif

#ifdef __cplusplus
#include <algorithm>
#include <array>
#include <ranges>
#include <span>
#else
_Static_assert(sizeof(void *) == 8, "linux/amd64 compiler required");
#endif

int main(void) {
    assert(sizeof(void *) == 8);
    assert(OPENSSL_version_major() == OPENSSL_VERSION_MAJOR);
    assert(zlibVersion()[0] == ZLIB_VERSION[0]);
    assert(ZSTD_versionNumber() == ZSTD_VERSION_NUMBER);
#ifdef __cplusplus
    std::array<int, 3> values{1, 2, 3};
    std::span<int> view(values);
    assert(std::ranges::count(view, 2) == 1);
#endif
    puts("compiler and linked-library assertions passed");
    return 0;
}
