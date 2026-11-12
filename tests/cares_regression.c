#include <assert.h>
#include <stdio.h>
#include <string.h>
#include <arpa/inet.h>
#include <ares.h>

#ifdef NDEBUG
#error "Build this regression with assertions enabled"
#endif

int main(void) {
    int version = 0;
    assert(strcmp(ares_version(&version), "1.34.9") == 0);
    assert(version == ARES_VERSION && sizeof(struct ares_in6_addr) == 16);
    assert(ares_library_init(ARES_LIB_INIT_ALL) == ARES_SUCCESS);
    assert(ares_library_initialized() == ARES_SUCCESS);
    assert(ares_threadsafety() == ARES_TRUE);

    struct ares_in6_addr address;
    char text[INET6_ADDRSTRLEN];
    assert(ares_inet_pton(AF_INET6, "2001:db8::1", &address) == 1);
    assert(ares_inet_ntop(AF_INET6, &address, text, sizeof(text)) == text);
    assert(strcmp(text, "2001:db8::1") == 0);
    assert(ares_inet_pton(AF_INET6, "2001:db8::1/64", &address) == 0);
    assert(ares_inet_pton(AF_INET6, "invalid-address", &address) == 0);

    size_t field_keys = 0, ipv6_keys = 0;
    for (unsigned int type = 1; type <= ARES_REC_TYPE_RAW_RR; ++type) {
        size_t count = 0;
        const ares_dns_rr_key_t *keys =
            ares_dns_rr_get_keys((ares_dns_rec_type_t)type, &count);
        assert(count == 0 || keys != NULL);
        for (size_t i = 0; i < count; ++i) {
            int ipv6 = ares_dns_rr_key_datatype(keys[i]) == ARES_DATATYPE_INADDR6;
            assert(ipv6 == (keys[i] == ARES_RR_AAAA_ADDR));
            field_keys++;
            ipv6_keys += ipv6;
        }
    }
    assert(field_keys > 40 && ipv6_keys == 1);

    struct in_addr server;
    assert(ares_inet_pton(AF_INET, "127.0.0.1", &server) == 1);
    struct ares_options options = {0};
    options.flags = ARES_FLAG_NOSEARCH | ARES_FLAG_NOALIASES;
    options.timeout = 50;
    options.tries = 1;
    options.servers = &server;
    options.nservers = 1;
    int mask = ARES_OPT_FLAGS | ARES_OPT_TIMEOUTMS | ARES_OPT_TRIES | ARES_OPT_SERVERS;
    ares_channel_t *channel = NULL;
    assert(ares_init_options(&channel, &options, mask) == ARES_SUCCESS);
    for (int i = 0; i < 32; ++i) {
        ares_channel_t *copy = NULL;
        struct ares_options saved = {0};
        int saved_mask = 0;
        assert(ares_dup(&copy, channel) == ARES_SUCCESS);
        assert(ares_save_options(copy, &saved, &saved_mask) == ARES_SUCCESS);
        assert((saved_mask & mask) == mask);
        assert(saved.flags == options.flags && saved.timeout == options.timeout);
        assert(saved.tries == 1 && saved.nservers == 1);
        assert(saved.servers[0].s_addr == server.s_addr);
        ares_destroy_options(&saved);
        ares_destroy(copy);
    }
    ares_destroy(channel);
    ares_library_cleanup();
    puts("c-ares 1.34.9: version, numeric address, threadsafety and 32 channel lifecycle checks passed; no DNS queries");
    return 0;
}
