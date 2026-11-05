# MediGuard strict metadata profile v1. Run only via the pinned offline verifier.
# No application protocol scripts, content scripts, signatures or site packages.
@load base/frameworks/logging
@load base/frameworks/analyzer
@load base/protocols/conn/main

module MediGuard;

redef Analyzer::disable_all = T;
redef LogAscii::use_json = T;
redef dpd_reassemble_first_packets = F;
redef tcp_content_deliver_all_orig = F;
redef tcp_content_deliver_all_resp = F;
redef tcp_content_delivery_ports_orig = {};
redef tcp_content_delivery_ports_resp = {};
redef udp_content_deliver_all_orig = F;
redef udp_content_deliver_all_resp = F;
redef udp_content_delivery_ports_orig = {};
redef udp_content_delivery_ports_resp = {};
redef record_all_packets = F;

const allowed: set[AllAnalyzers::Tag] = {
    AllAnalyzers::PACKETANALYZER_ANALYZER_ROOT,
    AllAnalyzers::PACKETANALYZER_ANALYZER_ETHERNET,
    AllAnalyzers::PACKETANALYZER_ANALYZER_VLAN,
    AllAnalyzers::PACKETANALYZER_ANALYZER_IP,
    AllAnalyzers::PACKETANALYZER_ANALYZER_TCP,
    AllAnalyzers::PACKETANALYZER_ANALYZER_UDP,
    AllAnalyzers::PACKETANALYZER_ANALYZER_ICMP,
    AllAnalyzers::ANALYZER_ANALYZER_TCP,
    AllAnalyzers::ANALYZER_ANALYZER_UDP,
    AllAnalyzers::ANALYZER_ANALYZER_ICMP,
    AllAnalyzers::ANALYZER_ANALYZER_CONNSIZE
};

event zeek_init() &priority=-10000
    {
    if ( zeek_version() != "9.0.1" || ! Analyzer::disable_all || |Analyzer::requested_analyzers| != 0 )
        Reporter::fatal("mediguard_profile_configuration_rejected");
    if ( dpd_reassemble_first_packets || tcp_content_deliver_all_orig || tcp_content_deliver_all_resp ||
         udp_content_deliver_all_orig || udp_content_deliver_all_resp || record_all_packets ||
         |tcp_content_delivery_ports_orig| != 0 || |tcp_content_delivery_ports_resp| != 0 ||
         |udp_content_delivery_ports_orig| != 0 || |udp_content_delivery_ports_resp| != 0 ||
         signature_files != "" )
        Reporter::fatal("mediguard_content_configuration_rejected");

    local names = enum_names(AllAnalyzers::Tag);
    for ( name in names )
        {
        local disable_tag = lookup_ID(name) as AllAnalyzers::Tag;
        if ( ! Analyzer::disable_analyzer(disable_tag) )
            Reporter::fatal("mediguard_analyzer_disable_failed");
        }
    for ( enable_tag in allowed )
        {
        if ( ! Analyzer::enable_analyzer(enable_tag) )
            Reporter::fatal("mediguard_analyzer_enable_failed");
        }
    for ( name in names )
        {
        local inventory_tag = lookup_ID(name) as AllAnalyzers::Tag;
        print fmt("MG_ANALYZER|%s|%s", name, inventory_tag in allowed ? "allowed" : "disabled");
        }
    for ( file_name in enum_names(Files::Tag) )
        {
        local file_tag = lookup_ID(file_name) as Files::Tag;
        if ( Files::__analyzer_enabled(file_tag) )
            Reporter::fatal("mediguard_file_analyzer_enabled");
        }
    local stream_ids: set[Log::ID] = set();
    for ( log_id in Log::active_streams )
        add stream_ids[log_id];
    for ( stream_id in stream_ids )
        {
        if ( stream_id != Conn::LOG && ! Log::disable_stream(stream_id) )
            Reporter::fatal("mediguard_log_stream_disable_failed");
        }
    if ( |Log::active_streams| != 1 || Conn::LOG !in Log::active_streams )
        Reporter::fatal("mediguard_unexpected_log_stream");
    print "MG_STREAM|Conn::LOG";
    if ( ! Log::remove_filter(Conn::LOG, "default") )
        Reporter::fatal("mediguard_log_filter_rejected");
    if ( ! Log::add_filter(Conn::LOG, [$name="mediguard_metadata", $path="conn",
        $include=set("ts", "uid", "id.orig_h", "id.orig_p", "id.resp_h", "id.resp_p",
            "proto", "conn_state", "duration", "orig_bytes", "resp_bytes", "orig_pkts",
            "resp_pkts", "orig_ip_bytes", "resp_ip_bytes", "missed_bytes", "history", "ip_proto")]) )
        Reporter::fatal("mediguard_log_filter_rejected");
    print "MG_PROFILE|strict-metadata-v1|9.0.1";
    }
