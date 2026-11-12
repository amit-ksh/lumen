#include <assert.h>
#include <stdint.h>
#include <stdio.h>
#include <string.h>

#include <pcap/pcap.h>

#ifdef NDEBUG
#error "Build this regression with assertions enabled"
#endif

static void rejected(struct bpf_insn *instructions, unsigned int count) {
    struct bpf_program program = {count, instructions};
    struct pcap_pkthdr header = {{0, 0}, 14, 14};
    const unsigned char ethernet_header[14] = {[12] = 0x08, [13] = 0x00};
    assert(pcap_offline_filter(&program, &header, ethernet_header) == 0);
}

int main(void) {
    assert(strstr(pcap_lib_version(), "libpcap version 1.10.7") != NULL);
    assert(sizeof(struct bpf_insn) == 8);
    assert(sizeof(struct bpf_program) == 16);
    assert(sizeof(struct pcap_pkthdr) == 24);

    struct bpf_insn invalid_opcode[] = {BPF_STMT(0xffff, 0)};
    struct bpf_insn missing_return[] = {BPF_STMT(BPF_LD | BPF_IMM, 1)};
    struct bpf_insn invalid_load[] = {
        BPF_STMT(BPF_LD | BPF_MEM, 16), BPF_STMT(BPF_RET | BPF_A, 0)};
    struct bpf_insn invalid_store[] = {
        BPF_STMT(BPF_ST, UINT32_MAX), BPF_STMT(BPF_RET | BPF_A, 0)};
    struct bpf_insn divide_zero[] = {
        BPF_STMT(BPF_LD | BPF_IMM, 1), BPF_STMT(BPF_ALU | BPF_DIV | BPF_K, 0),
        BPF_STMT(BPF_RET | BPF_A, 0)};
    struct bpf_insn modulo_zero[] = {
        BPF_STMT(BPF_LD | BPF_IMM, 1), BPF_STMT(BPF_ALU | BPF_MOD | BPF_K, 0),
        BPF_STMT(BPF_RET | BPF_A, 0)};
    struct bpf_insn backward_jump[] = {
        BPF_STMT(BPF_JMP | BPF_JA, UINT32_MAX), BPF_STMT(BPF_RET | BPF_K, 1)};
    struct bpf_insn escaped_jump[] = {
        BPF_STMT(BPF_JMP | BPF_JA, 100), BPF_STMT(BPF_RET | BPF_K, 1)};
    rejected(invalid_opcode, 1);
    rejected(missing_return, 1);
    rejected(invalid_load, 2);
    rejected(invalid_store, 2);
    rejected(divide_zero, 3);
    rejected(modulo_zero, 3);
    rejected(backward_jump, 2);
    rejected(escaped_jump, 2);

    pcap_t *capture = pcap_open_dead(DLT_EN10MB, 65535);
    assert(capture != NULL && pcap_datalink(capture) == DLT_EN10MB);
    struct bpf_program program;
    assert(pcap_compile(capture, &program, "ether proto 0x0800", 1,
                        PCAP_NETMASK_UNKNOWN) == 0);
    struct pcap_pkthdr header = {{0, 0}, 14, 14};
    unsigned char ethernet_header[14] = {[12] = 0x08, [13] = 0x00};
    assert(pcap_offline_filter(&program, &header, ethernet_header) != 0);
    ethernet_header[13] = 0x06;
    assert(pcap_offline_filter(&program, &header, ethernet_header) == 0);
    pcap_freecode(&program);
    pcap_close(capture);
    puts("libpcap 1.10.7: eight invalid-program checks, header-only filter "
         "positive/negative and ABI-size checks passed");
    return 0;
}
